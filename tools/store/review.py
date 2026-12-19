"""Preview selected Apple releases. Submit only the exact builds the owner confirmed in TestFlight.

The release tags identify the commit checked by release-gate.py. The release type, the build attachment,
listing, review notes and contact details are read-only here. Submit only a version on its own.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import apple_review  # noqa: E402
import push  # noqa: E402
from listing import load  # noqa: E402

PLATFORMS = {"mac": "MAC_OS", "ios": "IOS"}
SENT = {"WAITING_FOR_REVIEW", "IN_REVIEW", "ACCEPTED", "PENDING_APPLE_RELEASE", "PENDING_DEVELOPER_RELEASE",
        "PROCESSING_FOR_DISTRIBUTION", "READY_FOR_DISTRIBUTION", "PROCESSING_FOR_APP_STORE", "READY_FOR_SALE",
        "REPLACED_WITH_NEW_VERSION"}
ACTIVE = {"WAITING_FOR_REVIEW", "IN_REVIEW", "COMPLETING"}
READY = "READY_FOR_REVIEW"
UNCERTAIN = (push.ApiError, ValueError) + push.NETWORK_ERRORS


class ReviewClient(push.Client):
    """No automatic retries of a POST or the submission PATCH, even on an HTTP error."""
    retry_writes = False


class Stop(Exception):
    """A safe message for the operator. Never print an API response, contact or reviewer notes."""


def command(root, *args):
    return subprocess.run(args, cwd=root, capture_output=True, text=True, check=True).stdout.strip()


def release(root, target):
    sha = command(root, "git", "rev-parse", "--verify", f"refs/tags/{target.tag}^{{commit}}")
    try:
        command(root, sys.executable, str(Path(__file__).resolve().parents[1] / "release-gate.py"),
                target.name, "--commit", sha)
    except subprocess.CalledProcessError:
        return sha, False
    return sha, True


@dataclass(frozen=True)
class Target:
    name: str
    artifact: apple_review.Artifact

    @property
    def tag(self):
        return f"{self.name}-{self.artifact.version}-{self.artifact.build}"


def select(listing, name, value):
    platform = PLATFORMS[name]
    bundle = listing.config.get("bundleId")
    if not listing.app_id or not bundle or (name == "ios" and listing.ios is None):
        raise Stop(f"Check the app ID, bundle ID and {name} configuration.")
    tag = re.fullmatch(rf"{name}-([0-9]+(?:\.[0-9]+){{0,2}})-([0-9]+(?:\.[0-9]+){{0,2}})", value)
    if tag:
        return Target(name, apple_review.Artifact(platform, *tag.groups(), bundle))
    try:
        artifact = apple_review.archive(Path(value), bundle)
    except ValueError:
        raise Stop(f"Select the {name} archive or its {name}-<version>-<build> release tag.") from None
    if artifact.platform != platform:
        raise Stop(f"Wrong archive for {name}.")
    return Target(name, artifact)


@dataclass
class Plan:
    target: Target
    sha: str = ""
    gate: bool = False
    version: str = ""
    state: str = "missing"
    mode: str = "unknown"
    build: str = ""
    attached: str = "none"
    beta: str = "unknown"
    submission: str = ""
    status: str = "none"
    items: int = 0
    sent: bool = False
    issues: list[str] = field(default_factory=list)

    @property
    def confirmation(self):
        return f"{self.target.tag}@{self.sha}"

    @property
    def identity(self):
        return self.confirmation, self.version, self.build, self.mode

    def show(self):
        print(f"{self.target.artifact.label}  commit {self.sha or 'missing'}  CI {'passed' if self.gate else 'blocked'}")
        print(f"  version {self.state}  release {self.mode}  attached {self.attached}  TestFlight {self.beta}")
        print(f"  submission {self.status}  items {self.items}")
        for issue in self.issues:
            print(f"  ! {issue}")
        if self.sent:
            print("  Already sent. No changes.")
        elif not self.issues:
            print(f"  After the owner tests this build: --tested {self.confirmation}")


def listing_issues(api, listing, plan):
    page = push.ios_page(listing) if plan.target.name == "ios" else push.mac_page(listing)
    sync = push.Sync(listing, api, False)
    first = sync.first_version({"id": plan.version}, page)
    info = sync.app_info()
    infos = sync.localizations("appInfoLocalizations", f"/v1/appInfos/{info['id']}/appInfoLocalizations")
    versions = sync.localizations("appStoreVersionLocalizations",
                                  f"/v1/appStoreVersions/{plan.version}/appStoreVersionLocalizations")
    for lang in listing.langs:
        locale = listing.locale[lang]
        loc = versions.get(locale)
        if not loc or locale not in infos:
            yield f"{locale}: missing localization"
            continue
        fields = listing.fields(lang)
        want = push.version_fields(listing, lang, fields, page.prefix)
        if first:
            want.pop("whatsNew", None)
        elif not loc["attributes"].get("whatsNew"):
            yield f"{locale}: missing release notes"
        different = {**push.changed(want, loc["attributes"]),
                     **push.changed(push.info_fields(listing, lang, fields), infos[locale]["attributes"])}
        if different:
            yield f"{locale}: check {', '.join(sorted(different))}"
        sets = api.get_all(f"/v1/appStoreVersionLocalizations/{loc['id']}/appScreenshotSets?include=appScreenshots")
        available = {s["attributes"]["screenshotDisplayType"] for s in sets
                     if s["relationships"]["appScreenshots"]["data"]}
        for _, display in page.screenshots:
            if display not in available:
                yield f"{locale}: missing {display} screenshots"


def check_details(api, listing, plan):
    detail = api.request("GET", f"/v1/appStoreVersions/{plan.version}/appStoreReviewDetail")["data"]
    fields = detail["attributes"] if detail else {}
    if not all((fields.get(k) or "").strip() for k in ("contactFirstName", "contactLastName", "contactEmail", "contactPhone")):
        plan.issues.append("Incomplete App Review contact.")
    if fields.get("demoAccountRequired") and not all(fields.get(k) for k in ("demoAccountName", "demoAccountPassword")):
        plan.issues.append("Check the required demo account in App Store Connect.")
    try:
        expected = apple_review.instructions(listing, plan.target.artifact)
    except ValueError:
        plan.issues.append("Check the platform App Review template.")
    else:
        if fields.get("notes") != expected:
            plan.issues.append("Missing or stale App Review instructions.")
    plan.issues.extend(listing_issues(api, listing, plan))


def check_build(api, listing, plan):
    artifact = plan.target.artifact
    builds = api.get_all(f"/v1/builds?filter[app]={listing.app_id}&filter[version]={artifact.build}"
                         f"&filter[preReleaseVersion.platform]={artifact.platform}"
                         f"&filter[preReleaseVersion.version]={artifact.version}")
    current = api.request("GET", f"/v1/appStoreVersions/{plan.version}/build")["data"]
    if current:
        plan.attached = current["attributes"]["version"]
    if len(builds) != 1 or builds[0]["attributes"]["version"] != artifact.build:
        plan.issues.append("No unique matching build.")
        return
    plan.build = builds[0]["id"]
    if not current or current["id"] != plan.build or plan.attached != artifact.build:
        plan.issues.append("The attachment does not match the confirmed build.")
    attrs = builds[0]["attributes"]
    beta = api.request("GET", f"/v1/builds/{plan.build}/buildBetaDetail")["data"]
    states = [(beta or {}).get("attributes", {}).get(k) or "unknown" for k in ("internalBuildState", "externalBuildState")]
    plan.beta = "/".join(states)
    if plan.state not in SENT and (attrs.get("processingState") != "VALID" or attrs.get("expired") is not False
            or attrs.get("buildAudienceType") == "INTERNAL_ONLY" or "IN_BETA_TESTING" not in states):
        plan.issues.append("Check processing, expiration, App Store eligibility and TestFlight testing.")


def check_submission(api, listing, plan, owned):
    platform = plan.target.artifact.platform
    all_submissions = api.get_all(f"/v1/apps/{listing.app_id}/reviewSubmissions?filter[platform]={platform}"
                                  "&include=appStoreVersionForReview")
    pending = [s for s in all_submissions if s["attributes"]["state"] != "COMPLETE"]
    if not pending:
        plan.sent = plan.state in SENT
        if plan.state == READY:
            plan.issues.append("The version is ready but its draft is missing.")
        return
    if len(pending) != 1 or pending[0]["attributes"]["platform"] != platform:
        plan.issues.append("Multiple or unrelated pending submissions. Check App Store Connect.")
        plan.status = f"{len(pending)} pending"
        return
    sub = pending[0]
    plan.submission = sub["id"]
    plan.status = sub["attributes"]["state"]
    items = api.get_all(f"/v1/reviewSubmissions/{plan.submission}/items?include=appStoreVersion")
    plan.items = len(items)
    version = sub["relationships"]["appStoreVersionForReview"]["data"]
    if not items and not version and owned == plan.submission and plan.status == READY and plan.state in push.EDITABLE:
        return
    if (len(items) != 1 or not version or version["id"] != plan.version
            or (items[0]["relationships"]["appStoreVersion"]["data"] or {}).get("id") != plan.version):
        plan.issues.append("An empty, unrelated or mixed review draft needs manual inspection.")
    elif plan.status in ACTIVE and plan.state in SENT:
        plan.sent = True
    elif plan.status != READY or items[0]["attributes"]["state"] != READY or plan.state != READY:
        plan.issues.append("Submission and version states are not ready together. Recheck before retrying.")


def inspect(api, listing, target, owned=None, *, details=True):
    plan = Plan(target)
    artifact = target.artifact
    try:
        plan.sha, plan.gate = release(listing.config.root, target)
    except subprocess.CalledProcessError:
        plan.issues.append(f"Missing release tag {target.tag}.")
    if not plan.gate:
        plan.issues.append(f"Run release-gate.py {target.name} on this release commit.")
    if api.request("GET", f"/v1/apps/{listing.app_id}")["data"]["attributes"]["bundleId"] != artifact.bundle:
        raise Stop("The configured App Store record has the wrong bundle ID.")
    records = api.get_all(f"/v1/apps/{listing.app_id}/appStoreVersions?filter[platform]={artifact.platform}"
                          f"&filter[versionString]={artifact.version}")
    if len(records) != 1 or any(records[0]["attributes"].get(k) != v for k, v in
                                (("platform", artifact.platform), ("versionString", artifact.version))):
        plan.issues.append("No unique matching App Store version.")
        return plan
    plan.version = records[0]["id"]
    attrs = records[0]["attributes"]
    plan.mode = attrs.get("releaseType")
    plan.state = attrs.get("appVersionState") or attrs["appStoreState"]
    if plan.mode != (listing.release_type or "MANUAL"):
        plan.issues.append("Unexpected release mode. This command never changes it.")
    if plan.state not in SENT | {READY, "PREPARE_FOR_SUBMISSION", "DEVELOPER_REJECTED", "REJECTED", "METADATA_REJECTED"}:
        plan.issues.append("Check the App Store version state.")
    check_build(api, listing, plan)
    check_submission(api, listing, plan, owned)
    if details and not plan.sent:
        if not attrs.get("copyright"):
            plan.issues.append("Missing copyright.")
        check_details(api, listing, plan)
    return plan


def progress_file(root, target):
    directory = command(root, "git", "rev-parse", "--path-format=absolute", "--git-common-dir")
    return Path(directory) / f"apple-review-{target.name}.json"


def read_progress(file):
    if not file.exists():
        return {}
    try:
        data = json.loads(file.read_text())
        if data["step"] in ("create", "add", "submit") and isinstance(data["id"], str) and data["identity"]:
            return data
    except (ValueError, KeyError, TypeError):
        pass
    raise Stop(f"Inspect the interrupted operation in {file.name} and App Store Connect.")


def remember(file, plan, step, submission):
    # Exclusive creation also keeps two callers in the same repository from issuing the same write.
    with file.open("x") as stream:
        json.dump({"identity": plan.identity, "step": step, "id": submission}, stream)


def reconcile(plan, progress):
    if not progress:
        return
    if list(plan.identity) != progress["identity"]:
        plan.issues.append("An interrupted operation targets another release. Check App Store Connect.")
    elif plan.sent:
        return
    elif (progress["step"] == "submit" or not progress["id"] or progress["id"] != plan.submission
          or (progress["step"] == "add" and not plan.items)):
        plan.issues.append("The previous write is unconfirmed. Check App Store Connect before another attempt.")


def preview(api, listing, target, file, *, details=True):
    progress = read_progress(file)
    plan = inspect(api, listing, target, progress.get("id"), details=details)
    reconcile(plan, progress)
    return plan


def send(api, listing, original, file):
    """Submit one reviewed version. Stop across an uncertain write until its exact effect is visible."""
    import fcntl

    with file.with_suffix(".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        for _ in range(4):  # create, add, submit, read back
            plan = preview(api, listing, original.target, file)
            plan.show()
            if plan.issues or plan.identity != original.identity:
                raise Stop("The selection or its prerequisites changed. Review the preview again.")
            if plan.sent:
                file.unlink(missing_ok=True)
                return
            # Recheck the attachment and the complete item list after the slower listing checks.
            current = preview(api, listing, original.target, file, details=False)
            if current != plan:
                raise Stop("The draft changed during preflight. Run the preview again.")
            file.unlink(missing_ok=True)
            step = "create" if not plan.submission else "add" if not plan.items else "submit"
            remember(file, plan, step, plan.submission)
            try:
                if step == "create":
                    draft = api.create("reviewSubmissions", {"platform": plan.target.artifact.platform},
                                       {"app": ("apps", listing.app_id)})
                    if not draft.get("id"):
                        raise Stop("Missing draft ID. Inspect App Store Connect.")
                    # Only an acknowledged creation lets us populate an otherwise anonymous, empty draft.
                    temp = file.with_suffix(".new")
                    temp.write_text(json.dumps({**read_progress(file), "id": draft["id"]}))
                    temp.replace(file)
                elif step == "add":
                    api.create("reviewSubmissionItems", {}, {"reviewSubmission": ("reviewSubmissions", plan.submission),
                                                             "appStoreVersion": ("appStoreVersions", plan.version)})
                else:
                    api.update("reviewSubmissions", plan.submission, {"submitted": True})
            except UNCERTAIN as exc:
                # A definite rejection did not commit this step. Keep ownership of any previously created draft.
                status = getattr(exc, "status", None)
                if status in {400, 401, 403, 404, 409, 422}:
                    file.unlink()
                    if step == "add":
                        remember(file, plan, "create", plan.submission)
                    preview(api, listing, plan.target, file, details=False).show()
                    raise Stop("Apple rejected the request. Check the preview and resolve the cause before retrying.") from None
                print("  The response was uncertain. Reading the submission and version again.")
        raise Stop("No final read-back. Check App Store Connect.")


def run(api, listing, targets, submit, tested, progress=progress_file):
    plans = []
    for target in targets:
        file = progress(listing.config.root, target)
        plan = preview(api, listing, target, file)
        plan.show()
        plans.append((plan, file))
    if any(plan.issues for plan, _ in plans):
        raise Stop("Resolve the reported issues before submitting.")
    if not submit:
        return
    if sorted(tested) != sorted(plan.confirmation for plan, _ in plans):
        raise Stop("Confirm TestFlight for each exact release tag and commit, including any replacement build.")
    for plan, file in plans:
        if not plan.sent or file.exists():
            send(api, listing, plan, file)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    for name in PLATFORMS:
        parser.add_argument("--" + name, action="append", metavar="ARCHIVE_OR_TAG", help=f"the {name} archive or release tag")
    parser.add_argument("--submit", action="store_true", help="send only after explicit owner approval")
    parser.add_argument("--tested", action="append", default=[], metavar="TAG@COMMIT",
                        help="owner tested this exact release in TestFlight, once per selected platform")
    args = parser.parse_args(argv)
    if not (args.mac or args.ios) or any(len(getattr(args, name) or []) > 1 for name in PLATFORMS):
        parser.error("select at least one of --mac or --ios, at most once each")
    if args.submit != bool(args.tested):
        parser.error("--submit and --tested must be used together")
    listing = load()
    try:
        targets = [select(listing, name, getattr(args, name)[0]) for name in PLATFORMS if getattr(args, name)]
        run(ReviewClient(), listing, targets, args.submit, args.tested)
    except Stop as exc:
        sys.exit(str(exc))
    except (OSError, KeyError, IndexError, TypeError, ValueError, subprocess.CalledProcessError, push.ApiError):
        sys.exit("Cannot verify the release. Check the release gate and App Store Connect, then preview again.")


if __name__ == "__main__":
    from listing import companion
    companion.utf8_console()
    main()
