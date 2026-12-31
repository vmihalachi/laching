#!/usr/bin/env python3
"""Pushes the store listing (`store.dir`/<lang>.md) and the Apple uploads to App Store Connect, through its API.

Usage (from the app's root):
  python3 laching/tools/store/push.py --version 1.0 --status        # read only: what App Store Connect has, what's missing
  python3 laching/tools/store/push.py --version 1.0 [--create] [--build 4] [--only text,iap,screenshots] [lang ...]
  python3 laching/tools/store/push.py --archive <.xcarchive> --only text,review  # ios-text,review for iOS
  ... --apply        to write; without it nothing changes and the script prints what it would do.
  ... --build 4 --wait-build [minutes]   right after an upload: waits for App Store Connect to process the build
A push's lines are led by the minutes and seconds since it started, and print as they happen when sent to a file.

What it syncs, per language (companion.json's `store.apple` names the app, its locales and in-app purchases):
  text         App Information (name, subtitle, privacy URL) and the version page (description, keywords,
               promotional text, What's New, support and marketing URLs), plus the copyright
               (`store.apple.copyright`: set when configured; without it the version keeps its own) and the release
               type (`store.apple.releaseType`, MANUAL or AFTER_APPROVAL: set on an editable version when configured,
               and manual on a version it creates without it)
  iap          each in-app purchase's display name, description, review note and review screenshot (each left alone
               when its config has none); one that doesn't exist yet is created with its price and availability
               (`store.apple.iaps`). The name and description live in a version of the purchase: a changed text
               starts a new version when the last one was reviewed, which then needs App Review (submit it with the
               app), and is refused while one is with App Review
  screenshots  `store.apple.screenshots`/<lang>/*.png, in order; a set whose files all match is left alone
  review       platform instructions from store.apple.review.templates and --archive, or the legacy block under
               "App Review Information → Notes" in store.apple.review.notes. Contact details stay in App Store Connect.
  previews     `store.apple.previews`/preview-<lang>.mp4 (opt-in: --only ...,previews)
With `store.apple.ios` (a universal app), the iPhone and iPad version page too (on by default then):
  ios-text         the iOS version's page from the listing's `ios.*` fields (App Information is shared with the Mac)
  ios-screenshots  the iPhone 6.9" and iPad 13" sets, from `store.apple.ios.iphoneScreenshots`/<lang>/*.png and
                   `ios.ipadScreenshots`/<lang>/*.png, and the iPhone Duo's from `ios.duoScreenshots`/<lang>/*.png
                   (apple/duo by default; 1398x2034 or 2007x2853) when that folder exists: App Store Connect has no
                   screenshot set for the Duo, so they go through the App Asset Library, placed in file order
  ios-header       the iOS 27 product page header (`store.apple.ios.header`, apple/header.png by default: 3840x1646, no
                   alpha), one image placed on every language, in each placement group the App Asset Library's
                   reference data gives that size; on by default when the file exists
  ios-search       the iOS 27 search results asset (`store.apple.ios.searchResults`, apple/search-results.png by
                   default: 1920x1280 to 3840x2560, or 5244x2950, no alpha), placed like the header; on by default
                   when the file exists (without one, App Store search shows the screenshots)
The iOS version for --version is found or created (--create) like the Mac's, and --build is attached to it too; the
`review` part sets its App Review notes as well, and --status reports it (screenshots per display type) after the Mac's.
--build attaches a processed build (VALID) for the selected platform and --version. A missing or processing build is
reported as a problem and the rest is pushed without it; with --wait-build [minutes] (30 when no number is given) the
push asks again every 30 seconds until the build is VALID or the time is up, then goes on the same way. A build that
ends FAILED or INVALID stops the wait at once. The minutes go after the languages, or as --wait-build=45.
A field the listing doesn't have is left alone, and What's New is left out on a platform's first version (App Store
Connect refuses it there). Languages missing from App Store Connect
are added (App Information first: App Store Connect then adds them to the version, which is filled in rather than added
twice). The extra locales (`store.apple.extraLocales`: en-GB, es-MX, fr-CA, ...) are updated when they exist;
--extra-locales adds them too.

Credentials: an App Store Connect API key (Users and Access → Integrations → App Store Connect API →
Team Keys, access App Manager). Put the downloaded AuthKey_<KEY_ID>.p8 in
~/.appstoreconnect/private_keys/ (or point ASC_KEY_PATH at it) and export ASC_KEY_ID and ASC_ISSUER_ID.
"""

import argparse
import base64
import hashlib
import http.client
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import NamedTuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
import apple_review  # noqa: E402
from listing import Listing, load  # noqa: E402

API = "https://api.appstoreconnect.apple.com"
EDITABLE = {"PREPARE_FOR_SUBMISSION", "DEVELOPER_REJECTED", "REJECTED", "METADATA_REJECTED",
            "INVALID_BINARY"}
PARTS = ("text", "iap", "screenshots", "review", "previews", "ios-text", "ios-screenshots", "ios-header", "ios-search")
IPHONE_SCREENSHOTS = "APP_IPHONE_67"  # the 6.9" display (App Store Connect's name predates it)
IPAD_SCREENSHOTS = "APP_IPAD_PRO_3GEN_129"  # the 13" display
SCREENSHOT_NAMES = {IPHONE_SCREENSHOTS: 'iPhone 6.9"', IPAD_SCREENSHOTS: 'iPad 13"'}
# The App Asset Library's placement types: the product page header, the search results asset, and screenshots (the
# iPhone Duo's are only there, in its placement group).
HEADER = "PRODUCT_PAGE_HEADER_ASSET"
SEARCH = "APP_STORE_SEARCH_RESULTS_ASSET"
SCREENSHOT = "APP_SCREENSHOT"
DUO = "IPHONE_DUO_PROFILE"
# The sizes App Store Connect takes for each, for the problem a file of another size reports.
SIZES = {HEADER: "3840x1646", SEARCH: "1920x1280 to 3840x2560, or 5244x2950", DUO: "1398x2034 or 2007x2853"}


class Page(NamedTuple):
    """One platform's version page: its App Store Connect platform, the prefix of its listing fields and its
    screenshot sets as (folder of <lang>/*.png, display type)."""
    platform: str
    name: str
    prefix: str
    screenshots: tuple


def mac_page(listing: Listing):
    name = "macOS" if listing.platform == "MAC_OS" else listing.platform
    return Page(listing.platform, name, "apple", ((listing.screenshots, listing.screenshot_type),))


def ios_page(listing: Listing):
    return Page("IOS", "iOS", "ios", ((listing.iphone_screenshots, IPHONE_SCREENSHOTS),
                                      (listing.ipad_screenshots, IPAD_SCREENSHOTS)))


def info_fields(listing: Listing, lang, fields):
    return {"name": fields["apple.name"], "subtitle": fields["apple.subtitle"],
            "privacyPolicyUrl": listing.site(lang) + "privacy/"}


def version_fields(listing: Listing, lang, fields, prefix="apple"):
    site = listing.site(lang)
    want = {"description": fields[f"{prefix}.description"], "keywords": fields[f"{prefix}.keywords"],
            "promotionalText": fields[f"{prefix}.promo"], "supportUrl": site, "marketingUrl": site}
    if fields.get(f"{prefix}.whatsnew"):  # none on a first version: App Store Connect refuses it there
        want["whatsNew"] = fields[f"{prefix}.whatsnew"]
    return want


def review_image(listing: Listing, capture):
    """The window capture centered on a `review.size` canvas (sips, so the script stays standard-library only)."""
    out = listing.config.work_dir / "store" / "iap" / f"review-{capture.name}"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(capture.read_bytes())
    width, height = listing.review_size
    for args in (["-Z", str(height - 80)],
                 ["--padToHeightWidth", str(height), str(width), "--padColor", listing.review_background]):
        subprocess.run(["sips", *args, str(out)], check=True, capture_output=True)
    return out


def review_notes(listing: Listing):
    """The App Review notes: the text block under "App Review Information → Notes" in the review notes file."""
    text = listing.review_notes.read_text(encoding="utf-8")
    section = text.split("## App Review Information → Notes", 1)[1]
    return section.split("```text\n", 1)[1].split("\n```", 1)[0].strip()


def png_info(path):
    """(width, height, has alpha) from a PNG's IHDR chunk."""
    data = path.read_bytes()[:26]
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError(f"{path.name} isn't a PNG")
    return int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big"), data[25] in (4, 6)


def changed(want, have):
    return {k: v for k, v in want.items() if (have or {}).get(k) != v}


def stale(item):
    """True when App Store Connect will never finish an uploaded screenshot or asset library image, so it has to be
    deleted and uploaded again: FAILED, or left in AWAITING_UPLOAD by an upload that was never committed (no checksum)
    or that the commit didn't move on. Any other state reads as fine: a screenshot's UPLOAD_COMPLETE or COMPLETE, and
    the review states an asset library image reports once processed (APPROVED, PREPARE_FOR_SUBMISSION), whose
    placements on a live version can't be deleted. An item without a state reads as fine too."""
    attrs = item["attributes"]
    state = (attrs.get("assetDeliveryState") or {}).get("state") or attrs.get("state")
    return state in ("FAILED", "AWAITING_UPLOAD")


def md5(path):
    return hashlib.md5(path.read_bytes()).hexdigest()


# --- API client -------------------------------------------------------------------------------------


def der_to_raw(der):
    """ECDSA signature: DER SEQUENCE { r, s } (openssl's output) -> raw r || s (what JWT wants)."""
    def read(i):
        tag, n = der[i], der[i + 1]
        i += 2
        if n & 0x80:
            size = n & 0x7F
            n = int.from_bytes(der[i:i + size], "big")
            i += size
        return tag, der[i:i + n], i + n

    tag, body, _ = read(0)
    assert tag == 0x30, "not a DER sequence"
    der = body
    _, r, i = read(0)
    _, s, _ = read(i)
    return b"".join(x.lstrip(b"\0").rjust(32, b"\0") for x in (r, s))


def b64url(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def make_token(key_id, issuer, key_path, now=None):
    now = int(now or time.time())
    header = {"alg": "ES256", "kid": key_id, "typ": "JWT"}
    claims = {"iss": issuer, "iat": now, "exp": now + 1200, "aud": "appstoreconnect-v1"}
    signing_input = f"{b64url(json.dumps(header).encode())}.{b64url(json.dumps(claims).encode())}"
    der = subprocess.run(["openssl", "dgst", "-sha256", "-sign", str(key_path)],
                         input=signing_input.encode(), capture_output=True, check=True).stdout
    return f"{signing_input}.{b64url(der_to_raw(der))}"


class ApiError(Exception):
    def __init__(self, message, status=None):
        super().__init__(message)
        self.status = status


# A network failure (timeout, reset, DNS, an answer cut short) rather than an answer from the server: every OSError,
# since urlopen leaves a read that times out unwrapped and before Python 3.10 its socket.timeout is no TimeoutError, and
# http.client's own errors (IncompleteRead, BadStatusLine), which aren't OSErrors. HTTPError is an OSError too, so it is
# caught first. Seconds before a request that gets no answer fails.
NETWORK_ERRORS = (OSError, http.client.HTTPException)
TIMEOUT = 120


class Client:
    retry_writes = True

    def __init__(self):
        key_id, issuer = os.environ.get("ASC_KEY_ID"), os.environ.get("ASC_ISSUER_ID")
        if not key_id or not issuer:
            sys.exit("Set ASC_KEY_ID and ASC_ISSUER_ID (see the header of this script).")
        path = os.environ.get("ASC_KEY_PATH") or next(
            (p for p in (Path.home() / d / f"AuthKey_{key_id}.p8"
                         for d in (".appstoreconnect/private_keys", "private_keys", ".private_keys"))
             if p.exists()), None)
        if not path or not Path(path).exists():
            sys.exit(f"No AuthKey_{key_id}.p8 in ~/.appstoreconnect/private_keys (or set ASC_KEY_PATH).")
        self.key = (key_id, issuer, path)
        self.token, self.minted = None, 0

    def request(self, method, path, body=None):
        if time.time() - self.minted > 600:
            self.token, self.minted = make_token(*self.key), time.time()
        url = path if path.startswith("http") else API + path
        data = json.dumps(body).encode() if body is not None else None
        retry = method == "GET" or self.retry_writes
        for attempt in range(5):
            req = urllib.request.Request(url, data=data, method=method, headers={
                "Authorization": f"Bearer {self.token}", "Content-Type": "application/json"})
            try:
                with urllib.request.urlopen(req, timeout=TIMEOUT) as response:
                    raw = response.read()
                    return json.loads(raw) if raw else None
            except urllib.error.HTTPError as e:
                if retry and e.code in (429, 500, 502, 503) and attempt < 4:
                    time.sleep(2 ** attempt)
                    continue
                detail = e.read().decode(errors="replace")
                try:
                    detail = "; ".join(x.get("detail") or x.get("title", "") for x in json.loads(detail)["errors"])
                except (ValueError, KeyError, TypeError):
                    pass
                raise ApiError(f"{method} {url.removeprefix(API)}: {e.code} {detail}", e.code) from None
            except NETWORK_ERRORS as e:
                # A POST that timed out may have gone through, so only the requests that are safe to repeat are.
                if retry and method != "POST" and attempt < 4:
                    time.sleep(2 ** attempt)
                    continue
                raise ApiError(f"{method} {url.removeprefix(API)}: {e}") from None

    def get_all(self, path):
        query = path.partition("?")[2]
        has_limit = any(x.startswith("limit=") for x in query.split("&"))  # App Store Connect refuses a second one
        items, url = [], path if has_limit else path + ("&" if query else "?") + "limit=200"
        while url:
            page = self.request("GET", url)
            items += page["data"]
            url = page.get("links", {}).get("next")
        return items

    def create(self, kind, attributes, relationships, api="v1"):
        rel = {name: {"data": {"type": t, "id": i}} for name, (t, i) in relationships.items()}
        body = {"data": {"type": kind, **({"attributes": attributes} if attributes else {}), "relationships": rel}}
        return self.request("POST", f"/{api}/{kind}", body)["data"]

    def update(self, kind, id, attributes, api="v1"):
        self.request("PATCH", f"/{api}/{kind}/{id}", {"data": {"type": kind, "id": id, "attributes": attributes}})

    def delete(self, kind, id):
        self.request("DELETE", f"/v1/{kind}/{id}")

    def upload(self, operations, data):
        for op in operations:
            chunk = data[op["offset"]:op["offset"] + op["length"]]
            headers = {h["name"]: h["value"] for h in op.get("requestHeaders", [])}
            for attempt in range(5):  # each operation puts one chunk at its own URL: safe to repeat
                req = urllib.request.Request(op["url"], data=chunk, method=op["method"], headers=headers)
                try:
                    with urllib.request.urlopen(req, timeout=TIMEOUT):
                        break
                except NETWORK_ERRORS as e:
                    if attempt == 4 or isinstance(e, urllib.error.HTTPError) and e.code not in (429, 500, 502, 503):
                        raise ApiError(f"upload of bytes {op['offset']}+{op['length']}: {e}") from None
                    time.sleep(2 ** attempt)


STARTED = time.monotonic()


def elapsed():
    seconds = int(time.monotonic() - STARTED)
    return f"{seconds // 60}:{seconds % 60:02d}"


def log(message=""):
    """Prints a line led by the minutes and seconds since the run started, so a slow step shows in the log."""
    body = message.lstrip("\n")
    print(message[:len(message) - len(body)] + f"[{elapsed()}] {body}" if body else message)


# --wait-build: the minutes it waits when given no number, the seconds between two looks at the build, and the states
# App Store Connect leaves a build in for good (the others are PROCESSING and VALID).
WAIT_BUILD_MINUTES = 30
BUILD_POLL = 30
BUILD_ENDED = {"FAILED", "INVALID"}


# An in-app purchase's name and description are held by its versions (App Store Connect API 4.4.1). The newest one is
# open for edits as a draft, can't be changed while it is with App Review, and in any other state (approved, rejected,
# replaced) is followed by a new draft.
IAP_VERSION_DRAFT = "PREPARE_FOR_SUBMISSION"
IAP_VERSION_WITH_REVIEW = {"READY_FOR_REVIEW", "WAITING_FOR_REVIEW", "IN_REVIEW"}
IAP_VERSION_REVIEWED = {"APPROVED", "ACCEPTED"}


def iap_version(api, product):
    """An in-app purchase's newest version (None when it has none) and, when that one's text has still to be
    submitted to App Review (a draft, or one rejected or withdrawn), a few words saying so."""
    versions = api.get_all(f"/v2/inAppPurchases/{product['id']}/versions")
    version = max(versions, key=lambda v: v["attributes"].get("version") or 0, default=None)
    state = version and version["attributes"].get("state")
    waiting = version and state not in IAP_VERSION_WITH_REVIEW | IAP_VERSION_REVIEWED
    return version, (f"version {version['attributes'].get('version')} of its text is "
                     f"{(state or 'unknown').lower()}: submit it with the app" if waiting else None)


# --- sync -------------------------------------------------------------------------------------------


class Sync:
    def __init__(self, listing: Listing, client, apply, log=log, wait_build=None, clock=time.monotonic, sleep=time.sleep):
        self.listing, self.api, self.apply, self.log = listing, client, apply, log
        # --wait-build: the minutes to wait for a build that isn't processed yet (None: don't), on this clock.
        self.wait_build, self.clock, self.sleep = wait_build, clock, sleep
        self.problems = []
        self.mac = mac_page(listing)
        self.ios = ios_page(listing) if listing.ios is not None else None
        self.artifact = self.review_text = self.selected_build = None

    def select_archive(self, artifact, notes):
        """Resolve the platform, marketing version and build before any changes to either version."""
        self.log(f"App Review: {artifact.label}")
        self.artifact, self.review_text = artifact, notes
        self.selected_build = self.processed_build(artifact.build, artifact.platform, artifact.version)
        if self.selected_build is None:
            sys.exit("\n".join(self.problems))

    def step(self, what, action):
        """Logs one change and runs it with --apply; an API error is recorded and the run goes on."""
        self.log("  " + what)
        if not self.apply:
            return None
        try:
            return action()
        except ApiError as e:
            self.problems.append(f"{what}: {e}")
            self.log(f"    ! {e}")
            return None

    def version(self, version_string, create, build, page=None):
        page = page or self.mac
        if self.artifact and (page.platform, version_string, build) != self.artifact[:3]:
            sys.exit("The selected platform, version or build differs from the archive.")
        found = self.api.get_all(f"/v1/apps/{self.listing.app_id}/appStoreVersions?filter[platform]={page.platform}"
                                 f"&filter[versionString]={version_string}")
        if self.artifact and found:
            attrs = found[0]["attributes"]
            if len(found) != 1 or (attrs.get("platform"), attrs.get("versionString")) != self.artifact[:2]:
                sys.exit("No unique matching App Store version for the selected archive.")
            if self.apply and (attrs.get("appVersionState") or attrs.get("appStoreState")) not in EDITABLE:
                sys.exit("The selected App Store version is no longer editable.")
        if found:
            version = found[0]
            state = version["attributes"].get("appVersionState") or version["attributes"].get("appStoreState")
            self.log(f"{page.name} version {version_string}: {state}")
            if state not in EDITABLE:
                self.log("  Not editable in this state: only the promotional text can change.")
            # The copyright and the release type follow `store.apple.copyright` and `store.apple.releaseType` when
            # they're set; without one, it's the owner's call (and never a null written over what the version has).
            want = {"copyright": self.listing.copyright} if self.listing.copyright else {}
            if self.listing.release_type and state in EDITABLE:
                want["releaseType"] = self.listing.release_type
            attrs = changed(want, version["attributes"])
            if attrs:
                self.step(f"set {', '.join(attrs)} on the version",
                          lambda: self.api.update("appStoreVersions", version["id"], attrs))
        elif create:
            release = self.listing.release_type or "MANUAL"
            attributes = {"platform": page.platform, "versionString": version_string, "releaseType": release}
            if self.listing.copyright:
                attributes["copyright"] = self.listing.copyright
            version = self.step(f"create {page.name} version {version_string} ({release.lower().replace('_', ' ')} release)",
                                lambda: self.api.create("appStoreVersions", attributes,
                                                        {"app": ("apps", self.listing.app_id)}))
            if version is None and self.apply:
                return None
            version = version or {"id": None, "attributes": {}}  # dry run: it doesn't exist yet
        else:
            sys.exit(f"No {page.name} version {version_string} in App Store Connect; pass --create to add it.")
        if build:
            self.attach_build(version, build, page.platform, version_string)
        return version

    def first_version(self, version, page):
        """Whether the version is the platform's first: no other version of it in App Store Connect."""
        others = self.api.get_all(f"/v1/apps/{self.listing.app_id}/appStoreVersions?filter[platform]={page.platform}")
        return not [v for v in others if v["id"] != version["id"]]

    def processed_build(self, number, platform, marketing_version):
        """Return the selected version's build once App Store Connect has processed it (VALID). Record the problem
        and return None if it is missing or unfinished. With --wait-build, look again every BUILD_POLL seconds until
        the build is VALID, ends FAILED or INVALID, or the minutes are up; a look that fails during the wait (the
        network, a busy server) is logged and the next one tried."""
        # A previous iOS version can already have a valid build with this number while the new one is uploading.
        path = (f"/v1/builds?filter[app]={self.listing.app_id}&filter[version]={number}"
                f"&filter[preReleaseVersion.platform]={platform}&filter[preReleaseVersion.version]={marketing_version}")
        deadline = None if self.wait_build is None else self.clock() + self.wait_build * 60
        problem = None  # what the last look that got an answer found
        while True:
            try:
                builds = self.api.get_all(path)
            except ApiError as e:
                if problem is None:  # the first look fails as any other read does
                    raise
                self.log(f"    ! {e}")
            else:
                if len(builds) > 1 or (builds and builds[0]["attributes"].get("version") != number):
                    self.problems.append(f"Cannot identify a unique {platform} build {number}.")
                    return None
                state = builds[0]["attributes"].get("processingState") if builds else None
                if state == "VALID":
                    if problem:
                        self.log(f"  build {number} is VALID")
                    return builds[0]
                if state in BUILD_ENDED:  # no wait helps, with --wait-build or without
                    self.problems.append(f"build {number} is {state}: App Store Connect won't process it further, "
                                         "upload a new build number")
                    return None
                found = (f"build {number} is {state}, not VALID yet" if builds
                         else f"build {number} isn't in App Store Connect yet (still uploading?)")
                if deadline is not None and found != problem:
                    self.log(f"  {found}" + ("" if problem else f": waiting up to {self.wait_build:g} minutes"))
                problem = found
            left = 0 if deadline is None else deadline - self.clock()
            if left <= 0:
                self.problems.append(problem + (f" (waited {self.wait_build:g} minutes)" if deadline is not None else ""))
                return None
            self.sleep(min(BUILD_POLL, left))

    def attach_build(self, version, number, platform, marketing_version):
        build = self.selected_build or self.processed_build(number, platform, marketing_version)
        if build is None:
            return
        if version["id"]:
            current = self.api.request("GET", f"/v1/appStoreVersions/{version['id']}/build").get("data")
            if current and current["id"] == build["id"]:
                self.log(f"  build {number} is attached")
                return
        self.step(f"attach build {number}", lambda: self.api.request(
            "PATCH", f"/v1/appStoreVersions/{version['id']}/relationships/build",
            {"data": {"type": "builds", "id": build["id"]}}))
        if self.apply and self.artifact:
            self.check_attachment(version)

    def check_attachment(self, version):
        current = self.api.request("GET", f"/v1/appStoreVersions/{version['id']}/build").get("data")
        if not current or current["id"] != self.selected_build["id"]:
            sys.exit(f"{self.artifact.label}: the attached build changed. Check the draft before retrying.")

    def app_info(self):
        infos = self.api.get_all(f"/v1/apps/{self.listing.app_id}/appInfos")
        live = {"READY_FOR_DISTRIBUTION", "READY_FOR_SALE", "REPLACED_WITH_NEW_INFO"}
        return next((i for i in infos if (i["attributes"].get("state") or i["attributes"].get("appStoreState"))
                     not in live), infos[0])

    def localizations(self, kind, parent_path):
        return {x["attributes"]["locale"]: x for x in self.api.get_all(parent_path)} if parent_path else {}

    def sync_locale(self, kind, existing, locale, want, parent, api="v1"):
        """Creates or patches one localization; returns it (None in a dry run of a new one)."""
        have = existing.get(locale)
        if have is None:
            return self.step(f"{locale}: add the language ({kind})",
                             lambda: self.api.create(kind, {"locale": locale, **want}, parent, api=api))
        diff = changed(want, have["attributes"])
        if diff:
            self.step(f"{locale}: update {', '.join(diff)}", lambda: self.api.update(kind, have["id"], diff, api=api))
        return have

    def text(self, langs, version, extra, write, page=None):
        """Syncs the text when write is set (App Information, shared by the platforms, then the page's version);
        returns {locale: (lang, version localization or None)}."""
        page = page or self.mac
        first = write and self.first_version(version, page)
        vers = self.localizations("appStoreVersionLocalizations", version["id"] and
                                  f"/v1/appStoreVersions/{version['id']}/appStoreVersionLocalizations")
        if write:
            info = self.app_info()
            infos = self.localizations("appInfoLocalizations", f"/v1/appInfos/{info['id']}/appInfoLocalizations")
            # Adding a language to App Information also adds it to the version, empty: add those first, then
            # read the version's languages again so they are updated instead of created twice.
            for lang in langs:
                fields = self.listing.fields(lang)
                for locale in [self.listing.locale[lang]] + [x for x in self.listing.extra_locales.get(lang, []) if extra or x in vers]:
                    self.sync_locale("appInfoLocalizations", infos, locale, info_fields(self.listing, lang, fields),
                                     {"appInfo": ("appInfos", info["id"])})
            if self.apply:
                vers = self.localizations("appStoreVersionLocalizations", version["id"] and
                                          f"/v1/appStoreVersions/{version['id']}/appStoreVersionLocalizations")
        result = {}
        for lang in langs:
            fields = self.listing.fields(lang)
            want = version_fields(self.listing, lang, fields, page.prefix) if write else None
            if first:
                want.pop("whatsNew", None)
            for locale in [self.listing.locale[lang]] + [x for x in self.listing.extra_locales.get(lang, []) if extra or x in vers]:
                if not write:
                    result[locale] = (lang, vers.get(locale))
                    continue
                result[locale] = (lang, self.sync_locale(
                    "appStoreVersionLocalizations", vers, locale, want,
                    {"appStoreVersion": ("appStoreVersions", version["id"])}))
        return result

    def create_iap(self, product_id, spec):
        """Creates an in-app purchase with its price and availability; returns it (None in a dry run)."""
        self.log(f"In-app purchase {product_id}: missing")
        product = self.step(f"  create it: {spec['type'].lower()}, Family Sharing {'on' if spec['familySharing'] else 'off'}",
                            lambda: self.api.request("POST", "/v2/inAppPurchases", {"data": {
                                "type": "inAppPurchases",
                                "attributes": {"name": spec["reference"], "productId": product_id,
                                               "inAppPurchaseType": spec["type"], "familySharable": spec["familySharing"],
                                               **({"reviewNote": spec["reviewNote"]} if spec.get("reviewNote") else {})},
                                "relationships": {"app": {"data": {"type": "apps", "id": self.listing.app_id}}}}})["data"])
        if product is None:
            self.log(f"  price {spec['price']} in {self.listing.base_territory}, available in every territory")
            return None

        def price():
            points = self.api.get_all(f"/v2/inAppPurchases/{product['id']}/pricePoints"
                                      f"?filter[territory]={self.listing.base_territory}")
            point = next((x for x in points if x["attributes"]["customerPrice"] == spec["price"]), None)
            if point is None:
                raise ApiError(f"no {spec['price']} price point in {self.listing.base_territory}")
            self.api.request("POST", "/v1/inAppPurchasePriceSchedules", {
                "data": {"type": "inAppPurchasePriceSchedules", "relationships": {
                    "inAppPurchase": {"data": {"type": "inAppPurchases", "id": product["id"]}},
                    "baseTerritory": {"data": {"type": "territories", "id": self.listing.base_territory}},
                    "manualPrices": {"data": [{"type": "inAppPurchasePrices", "id": "${base}"}]}}},
                "included": [{"type": "inAppPurchasePrices", "id": "${base}", "attributes": {"startDate": None},
                              "relationships": {
                                  "inAppPurchaseV2": {"data": {"type": "inAppPurchases", "id": product["id"]}},
                                  "inAppPurchasePricePoint": {"data": {"type": "inAppPurchasePricePoints",
                                                                       "id": point["id"]}}}}]})
        self.step(f"  price {spec['price']} in {self.listing.base_territory}", price)

        def availability():
            territories = [{"type": "territories", "id": t["id"]} for t in self.api.get_all("/v1/territories")]
            self.api.request("POST", "/v1/inAppPurchaseAvailabilities", {"data": {
                "type": "inAppPurchaseAvailabilities", "attributes": {"availableInNewTerritories": True},
                "relationships": {"inAppPurchase": {"data": {"type": "inAppPurchases", "id": product["id"]}},
                                  "availableTerritories": {"data": territories}}}})
        self.step("  available in every territory", availability)
        return product

    def iaps(self, langs, extra):
        products = {p["attributes"]["productId"]: p for p in self.api.get_all(f"/v1/apps/{self.listing.app_id}/inAppPurchasesV2")}
        for product_id, spec in self.listing.iaps.items():
            product = products.get(product_id) or self.create_iap(product_id, spec)
            if product is None:
                continue
            self.log(f"In-app purchase {product_id}")
            if spec.get("reviewNote") and product["attributes"].get("reviewNote") != spec["reviewNote"]:
                self.step("  set the review note", lambda product=product: self.api.request(
                    "PATCH", f"/v2/inAppPurchases/{product['id']}", {"data": {
                        "type": "inAppPurchases", "id": product["id"], "attributes": {"reviewNote": spec["reviewNote"]}}}))
            if spec.get("reviewShot"):
                self.iap_review_screenshot(product, spec["screenshot"])
            self.iap_text(product, spec, langs, extra)

    def iap_text(self, product, spec, langs, extra):
        """Syncs one in-app purchase's display name and description. They belong to a version of the purchase, which
        App Review reads as a whole: an open draft is edited, a reviewed one is followed by a new draft only when
        the text differs, and one that is with App Review is left alone."""
        kind = "inAppPurchaseLocalizations"
        version, waiting = iap_version(self.api, product)
        state = version and version["attributes"].get("state")
        if waiting:
            self.log(f"  {waiting}")
        existing = self.localizations(kind, version and f"/v1/inAppPurchaseVersions/{version['id']}/localizations")
        wanted = {}
        for lang in langs:
            fields = self.listing.fields(lang)
            want = {"name": fields[spec["name"]], "description": fields[spec["description"]]}
            for locale in [self.listing.locale[lang]] + [x for x in self.listing.extra_locales.get(lang, []) if extra or x in existing]:
                wanted[locale] = want
        if not any(locale not in existing or changed(want, existing[locale]["attributes"])
                   for locale, want in wanted.items()):
            return
        if state in IAP_VERSION_WITH_REVIEW:
            self.problems.append(f"{product['attributes']['productId']}: its text is with App Review "
                                 f"({state.lower()}), so it was not changed; push it again after the review")
            return
        if state != IAP_VERSION_DRAFT:
            created = self.step("  start a new version for its text (it needs App Review: submit it with the app)",
                                lambda: self.api.create("inAppPurchaseVersions", {},
                                                        {"inAppPurchase": ("inAppPurchases", product["id"])}))
            if created is None and self.apply:
                return
            if created:
                # App Store Connect starts the draft from the text it has; a language it left out is carried over, so
                # a push of some languages doesn't drop the others.
                version, earlier = created, existing
                existing = self.localizations(kind, f"/v1/inAppPurchaseVersions/{version['id']}/localizations")
                for locale, have in earlier.items():
                    if locale not in existing and locale not in wanted:
                        wanted[locale] = {k: have["attributes"].get(k) for k in ("name", "description")}
        parent = {"version": ("inAppPurchaseVersions", version and version["id"])}
        for locale, want in wanted.items():
            self.sync_locale(kind, existing, locale, want, parent, api="v2")

    def iap_review_screenshot(self, product, capture):
        """Uploads the App Review screenshot for one in-app purchase unless the same file is already there and
        App Store Connect accepted it."""
        if capture is None or not capture.exists():
            self.problems.append(f"no review screenshot {capture} for {product['attributes']['productId']} "
                                 "(the app's screenshots.sh)")
            return
        f = review_image(self.listing, capture)
        have = self.api.request("GET", f"/v2/inAppPurchases/{product['id']}/appStoreReviewScreenshot").get("data")
        if have and not stale(have) and have["attributes"].get("sourceFileChecksum") == md5(f):
            return
        kind = "inAppPurchaseAppStoreReviewScreenshots"

        def upload():
            if have:
                self.api.delete(kind, have["id"])
            data = f.read_bytes()
            item = self.api.create(kind, {"fileName": f.name, "fileSize": len(data)},
                                   {"inAppPurchaseV2": ("inAppPurchases", product["id"])})
            self.api.upload(item["attributes"]["uploadOperations"], data)
            self.api.update(kind, item["id"], {"uploaded": True, "sourceFileChecksum": md5(f)})
        self.step(f"  review screenshot: {'replace' if have else 'upload'} {f.name}", upload)

    def media(self, localization, locale, files, set_kind, set_type_attr, set_type, item_kind):
        """Replaces a screenshot or preview set when its files differ from ours (compared by MD5) or one of them is
        stale."""
        sets_path = f"/v1/appStoreVersionLocalizations/{localization['id']}/{set_kind}" if localization else None
        sets = self.api.get_all(sets_path) if sets_path else []
        media_set = next((s for s in sets if s["attributes"][set_type_attr] == set_type), None)
        have = self.api.get_all(f"/v1/{set_kind}/{media_set['id']}/{item_kind}") if media_set else []
        if [x["attributes"].get("sourceFileChecksum") for x in have] == [md5(f) for f in files] \
                and not any(stale(x) for x in have):
            return
        label = f"screenshots ({set_type})" if item_kind == "appScreenshots" else "preview"
        self.log(f"  {locale}: {label}: replace {len(have)} with {len(files)} ({', '.join(f.name for f in files)})")
        if not self.apply or not localization:
            return
        if media_set is None:
            media_set = self.step(f"{locale}: create the {label} set", lambda: self.api.create(
                set_kind, {set_type_attr: set_type},
                {"appStoreVersionLocalization": ("appStoreVersionLocalizations", localization["id"])}))
            if media_set is None:
                return
        for item in have:
            self.step(f"{locale}: remove {item['attributes'].get('fileName')}",
                      lambda item=item: self.api.delete(item_kind, item["id"]))
        rel = {set_kind[:-1]: (set_kind, media_set["id"])}
        for f in files:
            def upload(f=f):
                data = f.read_bytes()
                attrs = {"fileName": f.name, "fileSize": len(data)}
                if item_kind == "appPreviews":
                    attrs["mimeType"] = "video/mp4"
                item = self.api.create(item_kind, attrs, rel)
                self.api.upload(item["attributes"]["uploadOperations"], data)
                self.api.update(item_kind, item["id"], {"uploaded": True, "sourceFileChecksum": md5(f)})
            self.step(f"{locale}: upload {f.name}", upload)

    def review(self, version, page=None):
        self.log(("" if page is None or page == self.mac else f"{page.name} ") + "App Review")
        if self.artifact:
            attrs = version["attributes"]
            if (page or self.mac).platform != self.artifact.platform or (version["id"] and
                    (attrs.get("platform"), attrs.get("versionString")) != self.artifact[:2]):
                sys.exit("The draft differs from the archive. No review notes sent.")
            if self.apply:
                self.check_attachment(version)
            notes = self.review_text
        elif self.listing.review_templates:
            sys.exit("Select an archive for this platform's review instructions.")
        elif not self.listing.review_notes.exists():
            self.log(f"  no {self.listing.review_notes.name} in {self.listing.dir.name}/: the notes are left alone")
            return
        else:
            notes = review_notes(self.listing)
        if not version["id"]:
            self.log("  set the notes (once the version exists)")
            return
        path = f"/v1/appStoreVersions/{version['id']}/appStoreReviewDetail"
        try:
            detail = self.api.request("GET", path).get("data")
            if detail and detail["attributes"].get("notes") == notes:
                self.log("  review notes unchanged")
                return
            self.log(f"  {'update' if detail else 'create'} the review notes ({len(notes)} characters)")
            if not self.apply:
                return
            if detail:
                self.api.update("appStoreReviewDetails", detail["id"], {"notes": notes})
            else:
                self.api.create("appStoreReviewDetails", {"notes": notes},
                                {"appStoreVersion": ("appStoreVersions", version["id"])})
            saved = self.api.request("GET", path).get("data")
            if not saved or saved["attributes"].get("notes") != notes:
                self.problems.append("Saved App Review notes differ from the selected instructions.")
            else:
                self.log("  saved review notes verified")
        except ApiError:
            # A validation error can echo private notes or contact data.
            self.problems.append("App Review details could not be verified. Check the draft before retrying.")

    def screenshots(self, localizations, page=None):
        for locale, (lang, localization) in localizations.items():
            for root, display_type in (page or self.mac).screenshots:
                folder = root / lang
                files = sorted(folder.glob("*.png"))
                if not files:
                    self.problems.append(f"{lang}: no screenshots in {folder} (store-screenshots.py, or the app's own script)")
                    continue
                self.media(localization, locale, files, "appScreenshotSets", "screenshotDisplayType", display_type,
                           "appScreenshots")

    def previews(self, localizations):
        for locale, (lang, localization) in localizations.items():
            f = self.listing.previews / f"preview-{lang}.mp4"
            if not f.exists():
                self.problems.append(f"{lang}: no {f}")
                continue
            self.media(localization, locale, [f], "appPreviewSets", "previewType", self.listing.preview_type,
                       "appPreviews")

    def placement_groups(self, placement_type, width, height):
        """The placement groups of `placement_type` whose specification takes a width x height image, from the App
        Asset Library's reference data (DEFAULT_PROFILE, platform ANY, for the header and the search results asset in
        October 2026): its identifiers aren't an enumeration, so they're read, never hard-coded. A Mac group, should
        one appear, is left out: these are the iOS page's."""
        refs = self.__dict__.setdefault("_refs", {})
        if placement_type not in refs:
            refs[placement_type] = self.api.request(
                "GET", f"/v1/appAssetLibraryRefData?filter[placementTypes]={placement_type}")["data"][0]["attributes"]
        ref = refs[placement_type]
        specs = {s["specId"] for s in ref.get("imageSpecs", []) if placement_type in s.get("compatiblePlacementTypes", [])
                 and s["dimensions"]["minWidth"] <= width <= s["dimensions"]["maxWidth"]
                 and s["dimensions"]["minHeight"] <= height <= s["dimensions"]["maxHeight"]}
        allowed = {g for f in ref.get("features", []) if f.get("featureId") == "APP_STORE_VERSIONS"
                   for p in f.get("placementPolicies", []) if p.get("placementType") == placement_type
                   for limit in p.get("groupLimits", []) for g in limit.get("groupIds", [])}
        platforms = {g["placementProfileGroupId"]: g.get("platform", "") for g in ref.get("placementProfileGroups", [])}
        return sorted(m["placementGroupId"] for t in ref.get("placementTypes", []) if t.get("placementTypeId") == placement_type
                      for m in t.get("specMappings", []) if specs & set(m.get("specs", []))
                      and m["placementGroupId"] in allowed
                      and not platforms.get(m["placementGroupId"], "MAC").startswith("MAC"))

    def header(self, localizations):
        """Places the product page header on every language's iOS version page, in each placement group that takes its
        size, replacing a header with another file there (the uploaded file's name carries its MD5)."""
        f = self.listing.ios_header
        if not f.exists():
            self.problems.append(f"no header {f} (3840x1646, no alpha)")
            return
        self.place(localizations, HEADER, lambda lang: [f], "header", "Product page header")

    def search_results(self, localizations):
        """Places the search results asset on every language's iOS version page, like the header."""
        f = self.listing.ios_search
        if not f.exists():
            self.problems.append(f"no search results asset {f} ({SIZES[SEARCH]}, no alpha)")
            return
        self.place(localizations, SEARCH, lambda lang: [f], "search", "Search results")

    def duo_screenshots(self, localizations):
        """Places each language's iPhone Duo screenshots, in file order, in the Duo's placement group."""
        def files(lang):
            found = sorted((self.listing.duo_screenshots / lang).glob("*.png"))
            if not found:
                self.problems.append(f"{lang}: no screenshots in {self.listing.duo_screenshots / lang}")
            return found
        self.place(localizations, SCREENSHOT, files, "duo", "iPhone Duo screenshot", group=DUO)

    def place(self, localizations, placement_type, files_for, prefix, reference, group=None):
        """Syncs one placement type on each language's iOS version page: `files_for(lang)` gives the PNGs, placed in
        that order in every placement group that takes their size (or in `group` alone, which must take it). A group
        whose images all match (the uploaded file's name carries its MD5) is left alone; otherwise its placements are
        replaced. Each file is uploaded to the app's Asset Library once, however many languages and runs use it: an
        image already there under that file name is reused, and each upload's reference name (unique in a library) is
        the label plus the file name. Screenshots go in the library's screenshots category, the rest in its creative
        assets (an image in the wrong one fails processing). A stale image (`stale`: failed, or stuck short of COMPLETE)
        is deleted with its placements and uploaded again, and a group with one placed counts as not matching."""
        images = None  # uploaded file name -> image id ("" in a dry run), read from the library on first use
        retry = {}  # uploaded file name -> ids of the stale images under that name
        gone = set()  # placements deleted with their stale image
        category = "APP_SCREENSHOTS_AND_PREVIEWS" if placement_type == SCREENSHOT else "CREATIVE_ASSETS"
        groups_for = {}  # (width, height) -> groups
        label = reference[0].lower() + reference[1:]

        def library():
            return self.api.request("GET", f"/v1/apps/{self.listing.app_id}/assetLibrary")["data"]["id"]

        def upload(f, name):
            for image_id in retry.pop(name, []):  # its reference name would clash with the new one's
                for p in self.api.request("GET", f"/v1/appAssetLibraryImages/{image_id}/placements")["data"]:
                    self.api.delete("appAssetLibraryPlacements", p["id"])  # an invalid placement blocks the delete
                    gone.add(p["id"])
                self.api.delete("appAssetLibraryImages", image_id)
            data = f.read_bytes()
            item = self.api.create("appAssetLibraryImages", {"fileName": name, "fileSize": len(data),
                                                             "category": category,
                                                             "referenceName": f"{reference} {name}"},
                                   {"assetLibrary": ("appAssetLibraries", library())})
            self.api.upload(item["attributes"]["uploadOperations"], data)
            self.api.update("appAssetLibraryImages", item["id"], {"uploaded": True})
            return item

        for locale, (lang, localization) in localizations.items():
            files = files_for(lang)
            if not files:
                continue
            groups = None
            for f in files:
                width, height, alpha = png_info(f)
                if alpha:
                    self.problems.append(f"{f.name} has an alpha channel; App Store Connect refuses it for a {label}")
                    groups = []
                    break
                if (width, height) not in groups_for:
                    groups_for[width, height] = self.placement_groups(placement_type, width, height)
                fits = [g for g in groups_for[width, height] if group in (None, g)]
                if not fits:
                    self.problems.append(f"{f.name}: no {label} placement takes {width}x{height} "
                                         f"({SIZES.get(group or placement_type, 'see App Store Connect')})")
                    groups = []
                    break
                groups = fits if groups is None else [g for g in groups if g in fits]
            if not groups:
                continue
            names = [f"{prefix}-{md5(f)[:12]}{f.suffix}" for f in files]
            placed = {}  # group -> [(placement id, file name)]
            if localization:
                page = self.api.request("GET", f"/v1/appStoreVersionLocalizations/{localization['id']}/placements"
                                               f"?filter[placementType]={placement_type}&include=image&limit=50") or {}
                file_names = {i["id"]: None if stale(i) else i["attributes"].get("fileName")
                              for i in page.get("included", [])}
                for p in page.get("data") or []:
                    if p["attributes"].get("placementType", placement_type) != placement_type:
                        continue
                    image_id = ((p.get("relationships", {}).get("image") or {}).get("data") or {}).get("id")
                    placed.setdefault(p["attributes"]["placementGroup"], []).append((p["id"], file_names.get(image_id)))
            for g in groups:
                have = placed.get(g, [])
                if sorted(n or "" for _, n in have) == sorted(names):
                    continue
                if images is None:
                    images = {}
                    for i in self.api.get_all(f"/v1/appAssetLibraries/{library()}/images"):
                        file_name = i["attributes"].get("fileName")
                        if stale(i):
                            retry.setdefault(file_name, []).append(i["id"])
                        else:
                            images[file_name] = i["id"]
                for f, name in zip(files, names):
                    if name not in images:
                        item = self.step(f"upload {f.name} ({prefix}) to the asset library",
                                         lambda f=f, name=name: upload(f, name))
                        if self.apply and item is None:
                            return
                        images[name] = (item or {}).get("id", "")
                what = ", ".join(f.name for f in files)
                self.log(f"  {locale}: {label} ({g}): " + (f"replace {len(have)} with {what}" if have else f"place {what}"))
                if not self.apply or not localization:
                    continue
                for placement_id, old in have:
                    if placement_id in gone:
                        continue
                    self.step(f"{locale}: remove the {label} {old}",
                              lambda placement_id=placement_id: self.api.delete("appAssetLibraryPlacements", placement_id))
                for name in names:
                    self.step(f"{locale}: place {name}", lambda g=g, name=name: self.api.create(
                        "appAssetLibraryPlacements", {"placementType": placement_type, "placementGroup": g},
                        {"appStoreVersionLocalization": ("appStoreVersionLocalizations", localization["id"]),
                         "image": ("appAssetLibraryImages", images[name])}))


def status(listing: Listing, api, version_string):
    """Prints what App Store Connect has for the version (the Mac's, and the iOS one with `store.apple.ios`) and what a
    submission still needs. The platforms number their versions apart, so one may lack it; exits non-zero only when
    none has it. Reads only."""
    missing = []
    mac = status_version(listing, api, version_string, mac_page(listing), missing)
    if not mac:
        print(f"No macOS version {version_string} in App Store Connect.")
    ios = listing.ios is not None and status_version(listing, api, version_string, ios_page(listing), missing)
    if listing.ios is not None and not ios:
        print(f"No iOS version {version_string} yet (push.py --create adds it)")
        missing.append(f"the iOS version {version_string}")
    if not mac and not ios:
        sys.exit(f"No version {version_string} in App Store Connect.")
    products = {p["attributes"]["productId"]: p for p in api.get_all(f"/v1/apps/{listing.app_id}/inAppPurchasesV2")}
    for product_id in listing.iaps:
        product = products.get(product_id)
        if not product:
            print(f"  {product_id}: not found")
            missing.append(f"in-app purchase {product_id}")
            continue
        shot = api.request("GET", f"/v2/inAppPurchases/{product['id']}/appStoreReviewScreenshot").get("data")
        delivery = ((shot or {}).get("attributes", {}).get("assetDeliveryState") or {})
        shot_state = delivery.get("state", "none") if shot else "none"
        errors = ", ".join(e.get("code", "") for e in delivery.get("errors") or [])
        _, waiting = iap_version(api, product)
        print(f"  {product_id}: {product['attributes'].get('state')}, review screenshot {shot_state}"
              + (f" ({errors})" if errors else "") + (f", {waiting}" if waiting else ""))
        if waiting:
            missing.append(f"{product_id} text in App Review")
        if not shot or stale(shot):
            missing.append(f"{product_id} review screenshot")
    print("\nStill needed: " + ("; ".join(missing) if missing else "nothing found missing"))


def status_version(listing: Listing, api, version_string, page, missing):
    """Prints one platform's version: its state, build, App Review details and, per language, its screenshots per
    display type and empty fields; adds what's missing to `missing`. False when App Store Connect has no such version."""
    found = api.get_all(f"/v1/apps/{listing.app_id}/appStoreVersions?filter[platform]={page.platform}"
                        f"&filter[versionString]={version_string}")
    if not found:
        return False
    version = found[0]
    attrs = version["attributes"]
    tag = "" if page == mac_page(listing) else f"{page.name} "  # the Mac's lines read as before
    print(f"{tag}Version {version_string}: {attrs.get('appVersionState') or attrs.get('appStoreState')}, "
          f"release {attrs.get('releaseType')}, copyright {attrs.get('copyright')!r}")
    build = api.request("GET", f"/v1/appStoreVersions/{version['id']}/build").get("data")
    print(f"  build: {build['attributes']['version'] if build else 'none attached'}")
    if not build:
        missing.append(f"a build on the {tag}version page")
    builds = api.get_all(f"/v1/builds?filter[app]={listing.app_id}&filter[preReleaseVersion.platform]={page.platform}"
                         "&sort=-uploadedDate")
    print("  builds: " + ", ".join(f"{b['attributes']['version']} {b['attributes'].get('processingState')}"
                                   for b in builds[:6]))
    review = api.request("GET", f"/v1/appStoreVersions/{version['id']}/appStoreReviewDetail").get("data")
    if review:
        r = review["attributes"]
        contact = all(r.get(k) for k in ("contactFirstName", "contactLastName", "contactPhone", "contactEmail"))
        print(f"  App Review: contact {'complete' if contact else 'incomplete'}, notes "
              f"{len(r.get('notes') or '')} characters, sign-in {'required' if r.get('demoAccountRequired') else 'not required'}")
        if not contact:
            missing.append(f"the {tag}App Review contact (name, phone, email)")
    else:
        print("  App Review: no details yet")
        missing.append(f"the {tag}App Review contact (name, phone, email)")
    for loc in api.get_all(f"/v1/appStoreVersions/{version['id']}/appStoreVersionLocalizations"):
        shots = {}
        for s in api.get_all(f"/v1/appStoreVersionLocalizations/{loc['id']}/appScreenshotSets"):
            kind = s["attributes"].get("screenshotDisplayType")
            shots[kind] = shots.get(kind, 0) + len(api.get_all(f"/v1/appScreenshotSets/{s['id']}/appScreenshots"))
        a = loc["attributes"]
        empty = [k for k in ("description", "keywords", "supportUrl") if not a.get(k)]
        counts = [(SCREENSHOT_NAMES.get(t, ""), shots.get(t, 0)) for _, t in page.screenshots]
        header = ""
        if page.platform == "IOS":
            def placements(placement_type, group=None):
                found = (api.request("GET", f"/v1/appStoreVersionLocalizations/{loc['id']}/placements"
                                            f"?filter[placementType]={placement_type}") or {}).get("data") or []
                return [p for p in found if p["attributes"].get("placementType", placement_type) == placement_type
                        and group in (None, p["attributes"].get("placementGroup"))]
            duo, placed, search = len(placements(SCREENSHOT, DUO)), len(placements(HEADER)), len(placements(SEARCH))
            if listing.duo_screenshots.exists():
                counts.append(("iPhone Duo", duo))
            header = (f", {placed} header placement{'' if placed == 1 else 's'}"
                      f", {search} search results placement{'' if search == 1 else 's'}")
        print(f"  {tag}{a['locale']}: " + ", ".join(f"{n} {name + ' ' if name else ''}screenshots" for name, n in counts)
              + header + (f", empty: {', '.join(empty)}" if empty else ""))
        missing += [f"{tag}{a['locale']} {name + ' ' if name else ''}screenshots" for name, n in counts if not n]
        missing += [f"{tag}{a['locale']} {k}" for k in empty]
    return True


def minutes(text):
    """--wait-build's number. argparse hands it the word after the flag, so a language there is refused by name."""
    try:
        value = float(text)
    except ValueError:
        value = 0
    if not 0 < value < float("inf"):
        raise argparse.ArgumentTypeError(f"{text!r} isn't a number of minutes above 0 (put the languages before "
                                         "--wait-build, or write --wait-build=45)")
    return value


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--version", help="the version string, for example 1.0.2")
    parser.add_argument("--archive", type=Path, help="supply the platform, version and build from a .xcarchive")
    parser.add_argument("--create", action="store_true", help="create the version if it doesn't exist")
    parser.add_argument("--build", help="attach this build number (CFBundleVersion) to the version")
    parser.add_argument("--wait-build", nargs="?", type=minutes, const=WAIT_BUILD_MINUTES, metavar="MINUTES",
                        help="wait for App Store Connect to finish processing --build's build, up to this many minutes "
                             f"({WAIT_BUILD_MINUTES} without a number), instead of going on without it")
    listing = load()
    default = "text,iap,screenshots,review" + (",ios-text,ios-screenshots" if listing.ios is not None else "") + (
        ",ios-header" if listing.ios is not None and listing.ios_header.exists() else "") + (
        ",ios-search" if listing.ios is not None and listing.ios_search.exists() else "")
    parser.add_argument("--only", default=default,
                        help=f"comma-separated parts: {', '.join(PARTS)} (default: {default}; the ios- parts need "
                             "store.apple.ios)")
    parser.add_argument("--extra-locales", action="store_true", help="also add en-GB, es-MX, fr-CA, ...")
    parser.add_argument("--apply", action="store_true", help="write the changes (default: dry run)")
    parser.add_argument("--status", action="store_true", help="read only: what App Store Connect has and still needs")
    parser.add_argument("langs", nargs="*", default=listing.langs)
    args = parser.parse_args()
    parts = set(args.only.split(","))
    if parts - set(PARTS) or not set(args.langs) <= set(listing.langs):
        parser.error(f"--only takes {', '.join(PARTS)}; languages are {' '.join(listing.langs)}")
    if listing.ios is None and any(p.startswith("ios-") for p in parts):
        parser.error("the ios- parts need store.apple.ios in companion.json")
    artifact = notes = None
    if args.archive:
        if args.status or "review" not in parts or not listing.review_templates:
            parser.error("--archive requires review with store.apple.review.templates")
        try:
            artifact = apple_review.archive(args.archive, listing.config.get("bundleId"))
            notes = apple_review.instructions(listing, artifact)
        except ValueError as exc:
            parser.error(str(exc))
        if (args.version and args.version != artifact.version) or (args.build and args.build != artifact.build):
            parser.error("--version or --build does not match the archive")
        if (artifact.platform == "IOS" and (listing.ios is None or parts & {"text", "screenshots", "previews"})) or (
                artifact.platform != "IOS" and any(p.startswith("ios-") for p in parts)):
            parser.error("select only the archive's platform with --only")
        args.version, args.build = artifact.version, artifact.build
    elif not args.status and "review" in parts and listing.review_templates:
        parser.error("platform-specific review instructions require --archive")
    if not args.version:
        parser.error("supply --version or --archive")
    if args.wait_build is not None and not args.build:
        parser.error("--wait-build waits for the build --build names")
    if not listing.app_id:
        sys.exit("companion.json has no store.apple.appId")
    if args.status:
        return status(listing, Client(), args.version)
    import check

    if not check.run(listing, args.langs):
        sys.exit("Fix the listing first (laching/tools/store/check.py).")

    sync = Sync(listing, Client(), args.apply, wait_build=args.wait_build)
    if not args.apply:
        log("Dry run: nothing is written. Add --apply to push.\n")
    # Each platform's version only when one of its parts asks for it: the Mac and iOS apps have their own version
    # numbers, so a push for one must not create the other's version of that number. `review` goes with the platform
    # whose parts are asked for, or with both when it's alone.
    mac_parts, ios_parts = parts & {"text", "screenshots", "previews"}, parts & {"ios-text", "ios-screenshots", "ios-header", "ios-search"}
    mac = bool(mac_parts) or ("review" in parts and not ios_parts)
    ios = sync.ios is not None and (bool(ios_parts) or ("review" in parts and not mac_parts))
    if artifact:
        mac, ios = artifact.platform == "MAC_OS", artifact.platform == "IOS"
        sync.select_archive(artifact, notes)
    if mac:
        version = sync.version(args.version, args.create, args.build)
        if version is None:
            sys.exit("\n".join(sync.problems))
    localizations = {}
    if parts & {"text", "screenshots", "previews"}:
        log("Text")
        localizations = sync.text(args.langs, version, args.extra_locales, write="text" in parts)
    if "iap" in parts:
        sync.iaps(args.langs, args.extra_locales)
    if "review" in parts and mac:
        sync.review(version)
    if "screenshots" in parts:
        log("Screenshots")
        sync.screenshots(localizations)
    if "previews" in parts:
        log("Previews")
        sync.previews(localizations)
    if ios:
        log("iOS")
        ios_version = sync.version(args.version, args.create, args.build, sync.ios)
        if ios_version is None:
            sys.exit("\n".join(sync.problems))
        if "review" in parts:
            sync.review(ios_version, sync.ios)
    if ios_parts:
        log("iOS text")
        ios_localizations = sync.text(args.langs, ios_version, args.extra_locales, write="ios-text" in parts,
                                      page=sync.ios)
        if "ios-screenshots" in parts:
            log("iOS screenshots")
            sync.screenshots(ios_localizations, sync.ios)
            if listing.duo_screenshots.exists():
                sync.duo_screenshots(ios_localizations)
        if "ios-header" in parts:
            log("iOS header")
            sync.header(ios_localizations)
        if "ios-search" in parts:
            log("iOS search results")
            sync.search_results(ios_localizations)
    if sync.problems:
        log("\nProblems:\n" + "\n".join(f"  {p}" for p in sync.problems))
        sys.exit(1)
    log(f"\nDone in {elapsed()}." if args.apply else f"\nDry run done in {elapsed()}.")


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):  # UTF-8 on a cp1252 Windows console too (companion.utf8_console)
        stream.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)  # a file gets each line at once
    main()
