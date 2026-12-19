"""App Review submission against a small stateful App Store Connect. No app, credential or network needed."""

from __future__ import annotations

import contextlib
import io
import sys
import tempfile
import time
import unittest
import urllib.error
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from support import TOOLS

sys.path.insert(0, str(TOOLS / "store"))
import push  # noqa: E402
import review  # noqa: E402

SHA = "5" * 40


def relationship(id):
    return {"data": {"id": id} if id else None}


class Record:
    def __init__(self, number):
        self.number = number
        self.mode = "MANUAL"
        self.version = "PREPARE_FOR_SUBMISSION"
        self.submission = None
        self.items = []
        self.failure = None
        self.attachment = number
        self.contact = "private contact"
        self.testing = "IN_BETA_TESTING"

    def ready(self, platform):
        self.submission = self.version = review.READY
        self.items = [platform]


class API:
    def __init__(self):
        self.records = {"MAC_OS": Record("12"), "IOS": Record("7")}
        self.writes = []
        self.checked = []
        self.pictures = True
        self.notes = "Instructions"

    def request(self, method, path):
        assert method == "GET"
        if path == "/v1/apps/app":
            return {"data": {"attributes": {"bundleId": "example.app"}}}
        platform = path.split("/")[3]
        entry = self.records[platform]
        if path.endswith("/build"):
            return {"data": {"id": platform if entry.attachment == entry.number else "old",
                             "attributes": {"version": entry.attachment}}}
        if path.endswith("/buildBetaDetail"):
            return {"data": {"attributes": {"internalBuildState": entry.testing, "externalBuildState": "NOT_APPLICABLE"}}}
        if path.endswith("/appStoreReviewDetail"):
            return {"data": {"attributes": {"notes": f"{self.notes} 2.0 {entry.number}", "contactFirstName": entry.contact,
                                             "contactLastName": "x", "contactEmail": "x", "contactPhone": "x"}}}
        raise AssertionError(path)

    def get_all(self, path):
        platform = "MAC_OS" if "MAC_OS" in path else "IOS"
        entry = self.records[platform]
        if "/appStoreVersions?" in path:
            return [{"id": platform, "attributes": {"versionString": "2.0", "appVersionState": entry.version,
                     "platform": platform, "copyright": "example", "releaseType": entry.mode}}]
        if "/builds?" in path:
            assert "filter[preReleaseVersion.version]=2.0" in path
            return [{"id": platform, "attributes": {"version": entry.number, "processingState": "VALID", "expired": False,
                                                    "buildAudienceType": "APP_STORE_ELIGIBLE"}}]
        if "/reviewSubmissions?" in path:
            self.checked.append((platform, entry.version, entry.submission))
            return [] if not entry.submission else [
                {"id": platform, "attributes": {"platform": platform, "state": entry.submission},
                 "relationships": {"appStoreVersionForReview": relationship(platform if entry.items else None)}}]
        if "/items?" in path:
            return [{"attributes": {"state": review.READY}, "relationships": {"appStoreVersion": relationship(x)}}
                    for x in entry.items]
        if path.endswith("/appInfos"):
            return [{"id": "public", "attributes": {}}]
        if path.endswith("/appInfoLocalizations"):
            return [{"attributes": {"locale": "en-US", "name": "Name", "subtitle": "Subtitle",
                                    "privacyPolicyUrl": "https://example.test/privacy/"}}]
        if path.endswith("/appStoreVersionLocalizations"):
            return [{"id": platform, "attributes": {"locale": "en-US", "description": "d", "keywords": "k",
                     "promotionalText": "p", "supportUrl": "https://example.test/", "marketingUrl": "https://example.test/"}}]
        if "/appScreenshotSets?" in path:
            return [{"attributes": {"screenshotDisplayType": kind}, "relationships": {"appScreenshots": {"data": [{}]}}}
                    for kind in ("Mac", push.IPAD_SCREENSHOTS, push.IPHONE_SCREENSHOTS)] if self.pictures else []
        raise AssertionError(path)

    def create(self, kind, attributes, relationships):
        if kind == "reviewSubmissions":
            platform = attributes["platform"]
            assert relationships == {"app": ("apps", "app")}
            self.writes.append((platform, "create"))
            entry = self.records[platform]
            assert entry.submission is None
            entry.submission = review.READY
            if entry.failure == "create":
                raise TimeoutError
            return {"id": platform}
        assert kind == "reviewSubmissionItems"
        platform = relationships["appStoreVersion"][1]
        assert relationships["reviewSubmission"] == ("reviewSubmissions", platform)
        entry = self.records[platform]
        self.writes.append((platform, "add"))
        assert not entry.items
        if entry.failure == "reject":
            raise push.ApiError("confidential response", 409)
        entry.ready(platform)
        if entry.failure == "add":
            raise TimeoutError
        return {"id": "item"}

    def update(self, kind, id, fields):
        assert kind == "reviewSubmissions" and fields == {"submitted": True}
        entry = self.records[id]
        self.writes.append((id, "submit"))
        assert entry.items == [id]
        if entry.failure == "unclear":
            raise TimeoutError
        entry.submission = entry.version = "WAITING_FOR_REVIEW"
        if entry.failure == "after":
            raise push.ApiError("confidential response")


class ReviewTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        templates = {p: root / p for p in review.PLATFORMS.values()}
        for p, path in templates.items():
            path.write_text(f"# App Review {p}\nInstructions {{version}} {{build}}")
        self.listing = SimpleNamespace(
            config=SimpleNamespace(get={"bundleId": "example.app"}.get, root=root), app_id="app", platform="MAC_OS",
            langs=["en"], locale={"en": "en-US"}, review_templates=templates, release_type="MANUAL", ios={},
            screenshot_type="Mac", screenshots=root, iphone_screenshots=root, ipad_screenshots=root,
            site=lambda _: "https://example.test/", fields=lambda _: {
                "apple.name": "Name", "apple.subtitle": "Subtitle",
                **{f"{p}.{k}": k[0] for k in ("description", "keywords", "promo") for p in ("apple", "ios")}})
        self.api = API()
        self.mac = self.api.records["MAC_OS"]
        self.ios = self.api.records["IOS"]
        self.targets = [review.select(self.listing, "mac", "mac-2.0-12"), review.select(self.listing, "ios", "ios-2.0-7")]
        self.tokens = [f"{t.tag}@{SHA}" for t in self.targets]
        self.progress = lambda folder, t: folder / (t.name + ".json")
        self.output = io.StringIO()
        redirect = contextlib.redirect_stdout(self.output)
        redirect.__enter__()
        self.addCleanup(redirect.__exit__, None, None, None)
        self.gate_target = review.release
        gate = mock.patch.object(review, "release", return_value=(SHA, True))
        self.gate = gate.start()
        self.addCleanup(gate.stop)

    def execute(self, submit=True):
        review.run(self.api, self.listing, self.targets, submit, self.tokens if submit else [], self.progress)

    def test_preview_reads_both_without_working_tree_or_remote_writes(self):
        self.execute(False)
        self.assertEqual(self.api.writes, [])
        self.assertFalse(list(self.listing.config.root.glob("*.json")))
        out = self.output.getvalue()
        for text in (*self.tokens, "TestFlight IN_BETA_TESTING", "attached 12", "attached 7", "CI passed", "release MANUAL"):
            self.assertIn(text, out)
        self.assertNotIn("private contact", out)
        self.assertNotIn("Instructions", out)

    def test_gate_and_replacement_build_block_both(self):
        self.gate.return_value = (SHA, False)
        with self.assertRaises(review.Stop):
            self.execute()
        self.gate.return_value = (SHA, True)
        self.ios.attachment = "8"
        with self.assertRaises(review.Stop):
            self.execute()
        self.ios.attachment = "7"
        self.tokens[1] = f"ios-2.0-6@{SHA}"
        with self.assertRaises(review.Stop):
            self.execute()
        self.assertEqual(self.api.writes, [])

    def test_refuse_new_commit_or_build_between_preview_and_writing(self):
        self.gate.side_effect = [(SHA, True), (SHA, True), ("7" * 40, True)]
        with self.assertRaises(review.Stop):
            self.execute()
        self.assertEqual(self.api.writes, [])

    def test_draft_must_match_only_the_selected_version(self):
        self.ios.ready("IOS")
        for items in ([], ["MAC_OS"], ["IOS", None], ["IOS", "IOS"]):
            self.ios.items = items
            with self.assertRaises(review.Stop):
                self.execute()
        self.ios.ready("IOS")
        self.ios.submission = "UNRESOLVED_ISSUES"
        with self.assertRaises(review.Stop):
            self.execute()
        self.assertEqual(self.api.writes, [])

    def test_bad_contact_stale_notes_unavailable_beta_wrong_mode_and_missing_assets(self):
        self.ios.contact = ""
        self.ios.testing = "EXPIRED"
        self.mac.mode = "AFTER_APPROVAL"
        self.api.pictures = False
        self.api.notes = "Do not log"
        with self.assertRaises(review.Stop):
            self.execute()
        for text in ("Incomplete App Review contact", "stale App Review", "TestFlight testing", "release mode", "screenshots"):
            self.assertIn(text, self.output.getvalue())
        self.assertNotIn(self.api.notes, self.output.getvalue())
        self.assertEqual(self.api.writes, [])

    def test_exact_draft_resumes_and_timeout_after_submission_is_read_back(self):
        self.mac.ready("MAC_OS")
        self.mac.failure = "after"
        self.ios.failure = "add"
        self.execute()
        self.execute()
        self.assertEqual(self.api.writes, [("MAC_OS", "submit"), ("IOS", "create"), ("IOS", "add"), ("IOS", "submit")])
        for platform in self.api.records:
            self.assertIn((platform, "WAITING_FOR_REVIEW", "WAITING_FOR_REVIEW"), self.api.checked)
        self.assertNotIn("confidential response", self.output.getvalue())

    def test_mac_success_and_ios_rejection_then_only_finish_ios(self):
        self.ios.failure = "reject"
        with self.assertRaises(review.Stop):
            self.execute()
        self.assertEqual(self.mac.version, "WAITING_FOR_REVIEW")
        self.ios.failure = None
        self.execute()
        self.assertEqual(self.api.writes, [("MAC_OS", "create"), ("MAC_OS", "add"), ("MAC_OS", "submit"),
                                           ("IOS", "create"), ("IOS", "add"), ("IOS", "add"), ("IOS", "submit")])
        self.assertNotIn("confidential response", self.output.getvalue())

    def test_ambiguous_creation_never_reposts_or_claims_an_unknown_empty_draft(self):
        self.mac.failure = "create"
        for _ in range(2):
            with self.assertRaises(review.Stop):
                self.execute()
        self.mac.submission = None  # even if a subsequent read is stale
        with self.assertRaises(review.Stop):
            self.execute()
        self.assertEqual(self.api.writes, [("MAC_OS", "create")])

    def test_ambiguous_patch_is_not_replayed_while_apple_still_shows_ready(self):
        self.mac.failure = "unclear"
        for _ in range(2):
            with self.assertRaises(review.Stop):
                self.execute()
        self.assertEqual(self.api.writes.count(("MAC_OS", "submit")), 1)
        self.mac.submission = self.mac.version = "IN_REVIEW"
        self.execute()
        self.assertEqual(self.api.writes.count(("MAC_OS", "submit")), 1)
        self.assertEqual(self.ios.version, "WAITING_FOR_REVIEW")

    def test_no_submission_request_is_retried_on_server_or_transport_error(self):
        api = object.__new__(review.ReviewClient)
        api.token, api.minted = "fake", time.time()
        for method in ("PATCH", "POST"):
            for error in (TimeoutError(), urllib.error.HTTPError("url", 503, "busy", {}, io.BytesIO(b"busy"))):
                with mock.patch("urllib.request.urlopen", side_effect=error) as call:
                    with self.assertRaises(push.ApiError):
                        api.request(method, "/v1/reviewSubmissions", {})
                    self.assertEqual(call.call_count, 1)

    def test_release_uses_platform_gate_on_the_tag_commit_without_dispatch(self):
        with mock.patch.object(review, "command", side_effect=[SHA, ""]) as cmd:
            self.assertEqual(self.gate_target(None, self.targets[1]), (SHA, True))
        self.assertIn("refs/tags/ios-2.0-7^{commit}", cmd.call_args_list[0].args)
        self.assertEqual(cmd.call_args.args[-3:], ("ios", "--commit", SHA))
        self.assertNotIn("--dispatch", cmd.call_args.args)

    def test_no_implicit_submission_or_repeated_platform(self):
        with contextlib.redirect_stderr(io.StringIO()):
            for args in (["--submit"], ["--tested", self.tokens[0]], ["--mac", self.targets[0].tag]):
                with self.assertRaises(SystemExit) as exc:
                    review.main(["--mac", self.targets[0].tag, *args])
                self.assertEqual(exc.exception.code, 2)
