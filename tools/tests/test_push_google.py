"""tools/store/push-google.py over the fixture app, without Google Play: the token request's signature, the plan a dry
run prints, what prepare --apply and release --apply send to a fake API, and the requests the client makes of them."""

from __future__ import annotations

import argparse
import base64
import hashlib
import importlib.util
import io
import json
import shutil
import subprocess
import tempfile
import unittest
import urllib.error
from contextlib import redirect_stderr
from pathlib import Path
from unittest import mock

from support import TOOLS, FixtureAppTestCase, quiet

spec = importlib.util.spec_from_file_location("push_google", TOOLS / "store" / "push-google.py")
push = importlib.util.module_from_spec(spec)
spec.loader.exec_module(push)

PNG = b"\x89PNG\r\n\x1a\n" + b"\0" * 16
AAB = b"PK\x03\x04" + b"a bundle" * 4
AAB_DIGEST = hashlib.sha256(AAB).hexdigest()
GOOGLE_PAGE = [
    "## Google Play", "",
    "### Title `google.title`", "", "```text", "Fixture", "```", "",
    "### Short description `google.short`", "", "```text", "A friend at the desk.", "```", "",
    "### Full description `google.full`", "", "```text", "Fixture says a line now and then.", "```", "",
    "### Supporter name `google.iap.supporter.name`", "", "```text", "Supporter", "```", "",
    "### Supporter description `google.iap.supporter.description`", "", "```text", "A thank-you.", "```", ""]


class FakeApi:
    """Answers like the Play Developer API from `listings`, `images`, `products`, `tracks` (name -> its releases) and
    `bundles`, and records every call; an uploaded bundle gets version code 7. `fail` holds the (method, path) calls
    that are refused."""

    def __init__(self, listings=(), images=None, products=(), tracks=None, bundles=(), fail=()):
        self.package = "app.fixture"
        self.listings, self.images, self.products = list(listings), images or {}, list(products)
        self.tracks = {"internal": [], "production": []} if tracks is None else tracks
        self.bundles, self.fail = list(bundles), fail
        self.calls, self.uploads = [], []

    def call(self, method, path, body=None, query=None, data=None, base=push.API, content_type=None):
        self.calls.append((method, path, body, query, data))
        if data is not None:
            self.uploads.append((path, base, content_type))
        if (method, path) in self.fail:
            raise push.ApiError(f"{method} {path}: 403 refused")
        if (method, path) == ("POST", "edits"):
            return {"id": "e1"}
        if (method, path) == ("GET", "edits/e1/tracks"):
            return {"tracks": [{"track": name, "releases": releases} for name, releases in self.tracks.items()]}
        if (method, path) == ("GET", "edits/e1/bundles"):
            return {"bundles": self.bundles}
        if (method, path) == ("POST", "edits/e1/bundles"):
            return {"versionCode": 7, "sha256": hashlib.sha256(data).hexdigest()}
        if method == "PUT" and path.startswith("edits/e1/tracks/"):
            return dict(body)
        if (method, path) == ("GET", "edits/e1/listings"):
            return {"listings": self.listings}
        if method == "PUT" and path.startswith("edits/e1/listings/"):
            return dict(body)
        if method == "GET" and path.startswith("edits/e1/listings/"):
            return {"images": self.images.get(path.removeprefix("edits/e1/listings/"), [])}
        if (method, path) == ("GET", "oneTimeProducts"):
            return {"oneTimeProducts": self.products}
        if path == "pricing:convertRegionPrices":
            return {"regionVersion": {"version": "2025/03"},
                    "convertedRegionPrices": {"IT": {"regionCode": "IT", "price": {"currencyCode": "EUR", "units": "1"}}}}
        return {}

    def paths(self, method):
        return [path for m, path, *_ in self.calls if m == method]


class PushGoogleTestCase(FixtureAppTestCase):
    def setUp(self):
        super().setUp()
        path = self.root / "companion.json"
        config = json.loads(path.read_text("utf8"))
        config["store"]["google"] = {"packageName": "app.fixture", "locales": {"en": "en-US"}}
        path.write_text(json.dumps(config), "utf8")
        en = self.root / "store-listing" / "en.md"
        en.write_text(en.read_text("utf8") + "\n".join(GOOGLE_PAGE), "utf8")
        google = self.root / "store-listing" / "google"
        (google / "phone" / "en").mkdir(parents=True)
        (google / "tablet" / "en").mkdir(parents=True)
        for file in (google / "icon-512.png", google / "feature-graphic.png", google / "phone" / "en" / "1-a.png",
                     google / "phone" / "en" / "2-b.png", google / "tablet" / "en" / "1-a.png"):
            file.write_bytes(PNG)
        self.bundle = self.root / "app-release.aab"
        self.bundle.write_bytes(AAB)
        self.store = push.load(self.root)

    def release(self, api, track="internal", rollout=100, draft=False, apply=True, not_sent=False):
        args = argparse.Namespace(bundle=self.bundle, track=track, rollout=rollout, draft=draft, apply=apply,
                                  not_sent_for_review=not_sent)
        return quiet(push.cmd_release, api, self.store, args)[1]

    def prepare(self, api, only="text,graphics,products", langs=("en",), apply=True, not_sent=False):
        args = argparse.Namespace(only=only, langs=list(langs), apply=apply, not_sent_for_review=not_sent)
        return quiet(push.cmd_prepare, api, self.store, args)[1]


class ConfigTests(PushGoogleTestCase):
    def test_locales_fall_back_to_apples_then_the_language(self):
        self.assertEqual(push.locale(self.store, "en"), "en-US")
        self.assertEqual(push.locale(self.store, "de"), "de-DE")
        self.assertEqual(push.locale(self.store, "it"), "it")

    def test_graphics_of_the_source_language_and_the_others(self):
        en = push.graphics(self.store, "en")
        self.assertEqual(list(en), list(push.IMAGES))
        self.assertEqual([file.name for file in en["phoneScreenshots"]], ["1-a.png", "2-b.png"])
        self.assertEqual(en["sevenInchScreenshots"], en["tenInchScreenshots"])
        self.assertEqual(push.graphics(self.store, "it"), {}, "a language without folders shows the source's")

    def test_money_is_units_and_nanos(self):
        self.assertEqual(push.money("0.99"), {"currencyCode": "USD", "units": "0", "nanos": 990000000})
        self.assertEqual(push.money("10"), {"currencyCode": "USD", "units": "10", "nanos": 0})

    def test_products_take_the_google_fields(self):
        self.assertEqual(push.products(self.store)["app.fixture.supporter"], {
            "listings": [{"languageCode": "en-US", "title": "Supporter", "description": "A thank-you."}],
            "price": "1.99"})


class PrepareTests(PushGoogleTestCase):
    def test_a_dry_run_without_credentials_lists_the_local_files(self):
        out = self.prepare(None, apply=False)
        self.assertIn("no credentials", out)
        self.assertIn("text en-US: update title, shortDescription, fullDescription", out)
        self.assertIn("graphics en-US phoneScreenshots: 1-a.png, 2-b.png", out)
        self.assertIn("product app.fixture.supporter: create, 1 languages, USD 1.99", out)

    def test_a_dry_run_against_play_writes_nothing(self):
        api = FakeApi()
        self.prepare(api, apply=False)
        self.assertEqual(api.paths("PUT") + api.paths("PATCH") + [p for p in api.paths("POST") if p != "edits"], [])
        self.assertEqual(api.paths("DELETE"), ["edits/e1"], "the unused edit is deleted")

    def test_apply_writes_the_text_and_graphics_then_commits(self):
        api = FakeApi()
        self.prepare(api, only="text,graphics")
        body = next(body for method, path, body, *_ in api.calls if method == "PUT")
        self.assertEqual(body, {"language": "en-US", "title": "Fixture", "shortDescription": "A friend at the desk.",
                                "fullDescription": "Fixture says a line now and then."})
        uploads = [path for path in api.paths("POST") if "/listings/" in path]
        self.assertEqual(uploads.count("edits/e1/listings/en-US/phoneScreenshots"), 2)
        self.assertEqual(uploads.count("edits/e1/listings/en-US/tenInchScreenshots"), 1)
        self.assertEqual(api.paths("POST")[-1], "edits/e1:commit")
        self.assertNotIn("edits/e1", api.paths("DELETE"), "a committed edit isn't deleted")

    def test_text_changes_keep_the_preview_for_its_language(self):
        (self.store.dir / "de.md").write_text("\n".join(GOOGLE_PAGE), "utf8")
        video = "https://example.org/preview"
        api = FakeApi(listings=[{"language": "en-US", "video": video}, {"language": "de-DE"}])
        self.prepare(api, only="text", langs=("en", "de"))
        writes = {body["language"]: body for method, _, body, *_ in api.calls if method == "PUT"}
        self.assertEqual(writes["en-US"]["video"], video)
        self.assertNotIn("video", writes["de-DE"])
        self.assertIn("edits/e1:commit", api.paths("POST"))

    def test_a_missing_or_replaced_preview_discards_the_edit(self):
        class ChangedPreview(FakeApi):
            def call(self, method, path, *args, **kwargs):
                result = super().call(method, path, *args, **kwargs)
                if method == "PUT":
                    result.pop("video", None)
                    result.update(self.replacement)
                return result

        for replacement in ({}, {"video": "https://example.org/other"}):
            with self.subTest(replacement=replacement):
                api = ChangedPreview(listings=[{"language": "en-US", "video": "https://example.org/original"}])
                api.replacement = replacement
                with self.assertRaisesRegex(push.ApiError, "en-US: .*preview video") as error:
                    self.prepare(api, only="text")
                self.assertNotIn("example.org", str(error.exception))
                self.assertNotIn("edits/e1:commit", api.paths("POST"))
                self.assertEqual(api.paths("DELETE"), ["edits/e1"])

    def test_matching_text_and_graphics_are_left_alone(self):
        digest = hashlib.sha256(PNG).hexdigest()
        listing = {"language": "en-US", "title": "Fixture", "video": "https://example.org/preview",
                   "shortDescription": "A friend at the desk.",
                   "fullDescription": "Fixture says a line now and then."}
        images = {f"en-US/{kind}": [{"sha256": digest}] * len(files)
                  for kind, files in push.graphics(self.store, "en").items()}
        api = FakeApi(listings=[listing], images=images)
        self.prepare(api, only="text,graphics")
        self.assertEqual(api.paths("PUT"), [])
        self.assertEqual([path for path in api.paths("POST") if "/listings/" in path], [])

    def test_not_sent_for_review_goes_on_the_commit(self):
        api = FakeApi()
        self.prepare(api, only="text", not_sent=True)
        commit = next(call for call in api.calls if call[1] == "edits/e1:commit")
        self.assertEqual(commit[3], {"changesNotSentForReview": "true"})

    def test_a_new_product_is_priced_in_every_region_and_activated(self):
        api = FakeApi()
        self.prepare(api, only="products")
        _, path, body, query, _ = next(call for call in api.calls if call[0] == "PATCH")
        self.assertEqual(path, "onetimeproducts/app.fixture.supporter")
        self.assertEqual(query["regionsVersion.version"], "2025/03")
        self.assertEqual(body["purchaseOptions"][0]["regionalPricingAndAvailabilityConfigs"],
                         [{"regionCode": "IT", "price": {"currencyCode": "EUR", "units": "1"}, "availability": "AVAILABLE"}])
        self.assertIn("oneTimeProducts/app.fixture.supporter/purchaseOptions:batchUpdateStates", api.paths("POST"))

    def test_an_active_product_is_not_activated_again(self):
        api = FakeApi(products=[{"productId": "app.fixture.supporter",
                                 "purchaseOptions": [{"purchaseOptionId": "buy", "state": "ACTIVE"}]}])
        self.prepare(api, only="products")
        self.assertEqual(len(api.paths("PATCH")), 1)
        self.assertFalse([path for path in api.paths("POST") if "batchUpdateStates" in path])

    def test_an_existing_product_keeps_its_prices(self):
        api = FakeApi(products=[{"productId": "app.fixture.supporter",
                                 "purchaseOptions": [{"purchaseOptionId": "buy", "state": "ACTIVE"}]}])
        self.prepare(api, only="products")
        _, _, body, query, _ = next(call for call in api.calls if call[0] == "PATCH")
        self.assertEqual(query["updateMask"], "listings")
        self.assertNotIn("purchaseOptions", body, "prices set in Play Console (tax-inclusive euros) aren't overwritten")
        self.assertEqual(query["regionsVersion.version"], "2025/03")


class ReleaseTests(PushGoogleTestCase):
    def put(self, api):
        """The one track update `api` got: (its path, its body)."""
        (path, body), = [(path, body) for method, path, body, *_ in api.calls if method == "PUT"]
        return path, body

    def test_a_dry_run_without_credentials_reads_the_file(self):
        out = self.release(None, rollout=10, apply=False)
        self.assertIn("no credentials", out)
        self.assertIn("bundle app-release.aab: upload (0.0 MB)", out)
        self.assertIn("track internal: release it to 10% of the track's users (inProgress)", out)

    def test_a_dry_run_against_play_writes_nothing(self):
        api = FakeApi(tracks={"internal": [{"versionCodes": ["6"], "status": "completed"}]})
        out = self.release(api, apply=False)
        self.assertIn("bundle app-release.aab: upload", out)
        self.assertIn("track internal: has 6 completed", out)
        self.assertIn("track internal: release the bundle to every user of the track (completed)", out)
        self.assertEqual(api.paths("PUT") + api.uploads + [p for p in api.paths("POST") if p != "edits"], [])
        self.assertEqual(api.paths("DELETE"), ["edits/e1"], "the unused edit is deleted")

    def test_apply_uploads_the_bundle_sets_the_track_and_commits(self):
        api = FakeApi()
        out = self.release(api)
        self.assertEqual(api.uploads, [("edits/e1/bundles", push.UPLOAD, "application/octet-stream")])
        _, _, _, query, data = next(call for call in api.calls if call[:2] == ("POST", "edits/e1/bundles"))
        self.assertEqual((query, data), ({"uploadType": "media"}, AAB))
        self.assertEqual(self.put(api), ("edits/e1/tracks/internal", {
            "track": "internal", "releases": [{"status": "completed", "versionCodes": ["7"]}]}))
        self.assertEqual(api.paths("POST")[-1], "edits/e1:commit")
        self.assertNotIn("edits/e1", api.paths("DELETE"), "a committed edit isn't deleted")
        self.assertIn("uploaded app-release.aab: version code 7", out)

    def test_an_unconfirmed_upload_stops_before_the_track_update(self):
        class Upload(FakeApi):
            def call(self, method, path, *args, **kwargs):
                result = super().call(method, path, *args, **kwargs)
                return self.reply if (method, path) == ("POST", "edits/e1/bundles") else result

        for reply in ({"versionCode": 7, "sha256": "0" * 64}, {"versionCode": 7}, {"sha256": AAB_DIGEST}):
            with self.subTest(reply=reply):
                api = Upload()
                api.reply = reply
                with self.assertRaisesRegex(push.ApiError, "app-release.aab"):
                    self.release(api)
                self.assertEqual(api.paths("PUT"), [])
                self.assertNotIn("edits/e1:commit", api.paths("POST"))
                self.assertEqual(api.paths("DELETE"), ["edits/e1"])

    def test_the_track_update_must_confirm_the_requested_release_before_commit(self):
        class Track(FakeApi):
            def call(self, method, path, *args, **kwargs):
                result = super().call(method, path, *args, **kwargs)
                return self.reply if method == "PUT" else result

        requested = {"versionCodes": ["7"], "status": "inProgress", "userFraction": 0.1}
        other = {"versionCodes": ["6"], "status": "completed"}
        for track, releases in (("internal", [requested]), ("production", []), ("production", [other]),
                                ("production", [{**requested, "versionCodes": ["7", "8"]}]),
                                ("production", [{**requested, "status": "halted"}]),
                                ("production", [{**requested, "userFraction": 0.5}]),
                                ("production", [requested, requested])):
            with self.subTest(track=track, releases=releases):
                api = Track()
                api.reply = {"track": track, "releases": releases}
                with self.assertRaisesRegex(push.ApiError, "production.*7 inProgress 10%"):
                    self.release(api, track="production", rollout=10)
                self.assertNotIn("edits/e1:commit", api.paths("POST"))
                self.assertEqual(api.paths("DELETE"), ["edits/e1"])

        api = Track(bundles=[{"versionCode": 7, "sha256": AAB_DIGEST}])
        api.reply = {"track": "production", "releases": [other, {**requested, "name": "New"}]}
        self.release(api, track="production", rollout=10)
        self.assertEqual(api.paths("POST"), ["edits", "edits/e1:commit"])

    def test_a_rollout_under_100_is_a_staged_release(self):
        api = FakeApi()
        self.release(api, track="production", rollout=10)
        self.assertEqual(self.put(api), ("edits/e1/tracks/production", {
            "track": "production", "releases": [{"status": "inProgress", "userFraction": 0.1, "versionCodes": ["7"]}]}))
        api = FakeApi()
        self.release(api, track="production", rollout=0.5)
        self.assertEqual(self.put(api)[1]["releases"][0]["userFraction"], 0.005)

    def test_a_draft_is_served_to_no_one(self):
        api = FakeApi()
        self.release(api, draft=True)
        self.assertEqual(self.put(api)[1]["releases"], [{"status": "draft", "versionCodes": ["7"]}])

    def test_a_bundle_play_already_has_is_released_without_an_upload(self):
        api = FakeApi(bundles=[{"versionCode": 5, "sha256": "0" * 64}, {"versionCode": 6, "sha256": AAB_DIGEST}],
                      tracks={"internal": [{"versionCodes": ["6"], "status": "completed"}], "production": []})
        out = self.release(api, track="production")
        self.assertIn("bundle app-release.aab: Google Play has it, version code 6", out)
        self.assertEqual(api.uploads, [])
        self.assertEqual(self.put(api)[1]["releases"], [{"status": "completed", "versionCodes": ["6"]}])

    def test_a_staged_rollout_is_raised_and_one_already_there_is_left_alone(self):
        tracks = {"production": [{"versionCodes": ["5"], "status": "completed"},
                                 {"versionCodes": ["6"], "status": "inProgress", "userFraction": 0.1}]}
        api = FakeApi(bundles=[{"versionCode": 6, "sha256": AAB_DIGEST}], tracks=tracks)
        out = self.release(api, track="production", rollout=10)
        self.assertIn("track production: has 5 completed; 6 inProgress 10%", out)
        self.assertIn("version code 6 is already released to 10% of the track's users; nothing to do", out)
        self.assertEqual(api.paths("PUT") + [p for p in api.paths("POST") if p != "edits"], [], "nothing is committed")
        self.assertEqual(api.paths("DELETE"), ["edits/e1"])

        api = FakeApi(bundles=[{"versionCode": 6, "sha256": AAB_DIGEST}], tracks=tracks)
        self.release(api, track="production", rollout=50)
        self.assertEqual(self.put(api)[1]["releases"],
                         [{"status": "inProgress", "userFraction": 0.5, "versionCodes": ["6"]}])
        self.assertEqual(api.paths("POST")[-1], "edits/e1:commit")

    def test_a_release_the_track_has_keeps_its_name_notes_and_countries(self):
        notes = [{"language": "en-US", "text": "Fixes."}, {"language": "it-IT", "text": "Correzioni."}]
        countries = {"countries": ["IT"], "includeRestOfWorld": False}
        tracks = {"production": [
            {"versionCodes": ["5"], "status": "completed", "name": "0.9", "releaseNotes": [{"language": "en-US"}]},
            {"name": "1.0 (6)", "versionCodes": ["6"], "status": "inProgress", "userFraction": 0.1,
             "releaseNotes": notes, "countryTargeting": countries, "inAppUpdatePriority": 3}]}
        kept = {"name": "1.0 (6)", "versionCodes": ["6"], "releaseNotes": notes, "countryTargeting": countries,
                "inAppUpdatePriority": 3}
        for how, state in (({"rollout": 50}, {"status": "inProgress", "userFraction": 0.5}),
                           ({"rollout": 100}, {"status": "completed"}), ({"draft": True}, {"status": "draft"})):
            api = FakeApi(bundles=[{"versionCode": 6, "sha256": AAB_DIGEST}], tracks=tracks)
            out = self.release(api, track="production", **how)
            self.assertEqual(self.put(api)[1], {"track": "production", "releases": [{**kept, **state}]}, how)
            self.assertIn("track production: its release of version code 6 keeps its name, releaseNotes, "
                          "countryTargeting, inAppUpdatePriority", out)
        self.assertEqual(tracks["production"][1]["userFraction"], 0.1, "the answer Google Play gave isn't changed")

        api = FakeApi(bundles=[{"versionCode": 6, "sha256": AAB_DIGEST}], tracks=tracks)
        out = self.release(api, track="production", rollout=50, apply=False)
        self.assertIn("keeps its name, releaseNotes", out, "the dry run says it too")
        self.assertEqual(api.paths("PUT"), [])

    def test_a_release_on_another_track_or_of_another_bundle_gives_nothing(self):
        tracks = {"internal": [{"name": "1.0 (6)", "versionCodes": ["6"], "status": "completed",
                                "releaseNotes": [{"language": "en-US", "text": "Fixes."}]}],
                  "production": [{"name": "0.9", "versionCodes": ["5"], "status": "completed",
                                  "releaseNotes": [{"language": "en-US", "text": "Old."}]}]}
        api = FakeApi(bundles=[{"versionCode": 6, "sha256": AAB_DIGEST}], tracks=tracks)
        out = self.release(api, track="production", rollout=10)
        self.assertEqual(self.put(api)[1]["releases"],
                         [{"status": "inProgress", "userFraction": 0.1, "versionCodes": ["6"]}])
        self.assertNotIn("keeps its", out)

    def test_a_track_play_does_not_list_is_refused_before_any_upload(self):
        api = FakeApi()
        with self.assertRaises(push.ApiError) as raised:
            self.release(api, track="beta")
        self.assertIn("no track 'beta' for app.fixture: its tracks are internal, production", str(raised.exception))
        self.assertEqual(api.uploads + api.paths("PUT"), [])
        self.assertEqual(api.paths("DELETE"), ["edits/e1"])

    def test_a_form_factor_track_is_encoded_in_the_path(self):
        api = FakeApi(tracks={"wear:production": []})
        self.release(api, track="wear:production")
        path, body = self.put(api)
        self.assertEqual((path, body["track"]), ("edits/e1/tracks/wear%3Aproduction", "wear:production"))

    def test_a_refused_upload_or_commit_deletes_the_edit(self):
        for fail in ("edits/e1/bundles", "edits/e1:commit"):
            api = FakeApi(fail={("POST", fail)})
            with self.assertRaises(push.ApiError):
                self.release(api)
            self.assertEqual(api.paths("DELETE"), ["edits/e1"], fail)

    def test_a_refused_delete_does_not_hide_the_refusal_before_it(self):
        api = FakeApi(fail={("POST", "edits/e1/bundles"), ("DELETE", "edits/e1")})
        err = io.StringIO()
        with self.assertRaises(push.ApiError) as raised, redirect_stderr(err):
            self.release(api)
        self.assertEqual(str(raised.exception), "POST edits/e1/bundles: 403 refused")
        self.assertIn("push-google: edit e1 was not deleted: DELETE edits/e1: 403 refused", err.getvalue())

        api = FakeApi(fail={("DELETE", "edits/e1")})
        with self.assertRaises(push.ApiError) as raised:
            self.release(api, apply=False)
        self.assertEqual(str(raised.exception), "DELETE edits/e1: 403 refused", "with nothing before it, it is the error")

    def test_not_sent_for_review_goes_on_the_commit(self):
        api = FakeApi()
        self.release(api, not_sent=True)
        commit = next(call for call in api.calls if call[1] == "edits/e1:commit")
        self.assertEqual(commit[3], {"changesNotSentForReview": "true"})

    def test_status_lists_the_tracks_and_their_releases(self):
        api = FakeApi(tracks={"internal": [], "production": [
            {"versionCodes": ["5"], "status": "completed"},
            {"versionCodes": ["6"], "status": "inProgress", "userFraction": 0.05}]})
        out = quiet(push.cmd_status, api, self.store, argparse.Namespace())[1]
        self.assertIn("track internal: no release", out)
        self.assertIn("track production: 5 completed; 6 inProgress 5%", out)
        self.assertEqual(api.paths("DELETE"), ["edits/e1"])

    def test_status_prints_the_rest_when_the_tracks_are_refused(self):
        listing = {"language": "en-US", "title": "Fixture"}
        api = FakeApi(listings=[listing], products=[{"productId": "app.fixture.supporter"}],
                      fail={("GET", "edits/e1/tracks")})
        out = quiet(push.cmd_status, api, self.store, argparse.Namespace())[1]
        self.assertIn("en-US    'Fixture'", out)
        self.assertIn("tracks: not listed (GET edits/e1/tracks: 403 refused)", out)
        self.assertIn("app.fixture.supporter: 0 languages, no purchase option", out)
        self.assertEqual(api.paths("DELETE"), ["edits/e1"])


class MainTests(PushGoogleTestCase):
    """The command line, with the credentials file a test's own: never the one in the user's folder."""

    def main(self, *argv, api=None, key=True):
        """main(argv) with a fake client: (0, what it printed), or (the exit's status or message, its stderr)."""
        path = self.root / "credentials.json"
        if key:
            path.write_text(json.dumps({"client_email": "push@fixture.iam"}), "utf8")
        client = (lambda package, key: api) if api else (lambda package, key: self.fail("no client"))
        err = io.StringIO()
        with mock.patch.dict("os.environ", {"GOOGLE_PLAY_CREDENTIALS": str(path)}), redirect_stderr(err):
            try:
                return quiet(push.main, list(argv), client)
            except SystemExit as stop:
                return stop.code, err.getvalue()

    def test_release_is_a_dry_run_without_apply(self):
        api = FakeApi()
        status, out = self.main("release", str(self.bundle), "--track", "internal", api=api)
        self.assertEqual(status, 0)
        self.assertIn("track internal: release the bundle to every user of the track (completed)", out)
        self.assertEqual(api.uploads + api.paths("PUT"), [])

    def test_release_apply_releases_the_bundle(self):
        api = FakeApi()
        status, out = self.main("release", str(self.bundle), "--track", "production", "--rollout", "20", "--apply",
                                api=api)
        self.assertEqual(status, 0)
        self.assertIn("committed edit e1", out)
        body = next(body for method, _, body, *_ in api.calls if method == "PUT")
        self.assertEqual(body["releases"], [{"status": "inProgress", "userFraction": 0.2, "versionCodes": ["7"]}])

    def test_release_without_credentials(self):
        status, out = self.main("release", str(self.bundle), "--track", "internal", key=False)
        self.assertEqual(status, 0)
        self.assertIn("no credentials", out)
        message, _ = self.main("release", str(self.bundle), "--track", "internal", "--apply", key=False)
        self.assertIn("push-google: no credentials", message)

    def test_release_refuses_what_it_cannot_mean(self):
        for argv, why in (
                (["release", str(self.bundle)], "--track"),
                (["release", str(self.bundle), "--track", "internal", "--rollout", "0"], "--rollout takes a percentage"),
                (["release", str(self.bundle), "--track", "internal", "--rollout", "150"], "--rollout takes a percentage"),
                (["release", str(self.bundle), "--track", "internal", "--rollout", "-5"], "--rollout takes a percentage"),
                (["release", str(self.bundle), "--track", "internal", "--rollout", "nan"], "--rollout takes a percentage"),
                # A fraction that rounds to 0 or to 1 is not a staged rollout, and the API refuses both.
                (["release", str(self.bundle), "--track", "internal", "--rollout", "0.00001"],
                 "--rollout takes a percentage"),
                (["release", str(self.bundle), "--track", "internal", "--rollout", "99.9999999"],
                 "--rollout takes a percentage"),
                (["release", str(self.bundle), "--track", "internal", "--rollout", "10", "--draft"], "not allowed with"),
                (["release", str(self.root / "none.aab"), "--track", "internal"], "isn't an app bundle"),
                (["release", str(self.root / "companion.json"), "--track", "internal"], "isn't an app bundle")):
            status, err = self.main(*argv)
            self.assertEqual(status, 2, argv)
            self.assertIn(why, err, argv)

    def test_the_smallest_and_the_largest_staged_rollout(self):
        for rollout, fraction in (("0.0001", 0.000001), ("99.9999", 0.999999)):
            api = FakeApi()
            status, _ = self.main("release", str(self.bundle), "--track", "production", "--rollout", rollout, "--apply",
                                  api=api)
            self.assertEqual(status, 0, rollout)
            body = next(body for method, _, body, *_ in api.calls if method == "PUT")
            self.assertEqual(body["releases"], [{"status": "inProgress", "userFraction": fraction, "versionCodes": ["7"]}])

    def test_an_api_error_ends_the_run_with_its_message(self):
        message, _ = self.main("release", str(self.bundle), "--track", "beta", "--apply", api=FakeApi())
        self.assertIn("push-google: Google Play has no track 'beta'", message)


class ClientTests(unittest.TestCase):
    """The requests the client makes, read from what it hands the opener: nothing is sent."""

    def setUp(self):
        self.requests = []
        self.client = push.Client.__new__(push.Client)   # without the token request __init__ makes
        self.client.package, self.client.token, self.client.open = "app.fixture", "token", self.opener

    def opener(self, request):
        self.requests.append(request)
        answer = mock.MagicMock()
        answer.__enter__.return_value.read.return_value = b'{"versionCode": 7}'
        return answer

    def test_a_bundle_goes_to_the_upload_host_as_octet_stream(self):
        answer = self.client.call("POST", "edits/e1/bundles", query={"uploadType": "media"}, data=AAB, base=push.UPLOAD,
                                  content_type=push.BUNDLE_TYPE)
        request, = self.requests
        self.assertEqual(answer, {"versionCode": 7})
        self.assertEqual(request.get_method(), "POST")
        self.assertEqual(request.full_url, "https://androidpublisher.googleapis.com/upload/androidpublisher/v3/"
                                           "applications/app.fixture/edits/e1/bundles?uploadType=media")
        self.assertEqual(request.get_header("Content-type"), "application/octet-stream")
        self.assertEqual(request.get_header("Authorization"), "Bearer token")
        self.assertEqual(request.data, AAB)

    def test_a_dropped_connection_is_an_api_error(self):
        for error in (urllib.error.URLError("no route to host"), ConnectionResetError("reset by peer")):
            self.client.open = mock.Mock(side_effect=error)
            with self.assertRaises(push.ApiError) as raised:
                self.client.call("POST", "edits/e1/bundles", query={"uploadType": "media"}, data=AAB, base=push.UPLOAD,
                                 content_type=push.BUNDLE_TYPE)
            self.assertIn("POST https://androidpublisher.googleapis.com/upload/", str(raised.exception))
            self.assertIn(str(error), str(raised.exception))

    def test_an_image_is_still_a_png_and_a_track_update_is_json(self):
        self.client.call("POST", "edits/e1/listings/en-US/icon", query={"uploadType": "media"}, data=PNG,
                         base=push.UPLOAD)
        body = {"track": "internal", "releases": [{"status": "completed", "versionCodes": ["7"]}]}
        self.client.call("PUT", "edits/e1/tracks/internal", body)
        image, track = self.requests
        self.assertEqual(image.get_header("Content-type"), "image/png")
        self.assertEqual(track.get_method(), "PUT")
        self.assertEqual(track.full_url, "https://androidpublisher.googleapis.com/androidpublisher/v3/"
                                         "applications/app.fixture/edits/e1/tracks/internal")
        self.assertEqual(track.get_header("Content-type"), "application/json")
        self.assertEqual(json.loads(track.data), body)


@unittest.skipUnless(shutil.which("openssl"), "needs openssl")
class AssertionTests(unittest.TestCase):
    def test_the_token_request_is_signed_with_the_key(self):
        with tempfile.TemporaryDirectory() as tmp:
            key, public = Path(tmp) / "key.pem", Path(tmp) / "public.pem"
            subprocess.run(["openssl", "genpkey", "-algorithm", "RSA", "-pkeyopt", "rsa_keygen_bits:2048", "-out",
                            key], check=True, capture_output=True)
            subprocess.run(["openssl", "pkey", "-in", key, "-pubout", "-out", public], check=True, capture_output=True)
            jwt = push.assertion({"client_email": "push@fixture.iam", "token_uri": "https://oauth2.googleapis.com/token",
                                  "private_key": key.read_text()}, now=1000)
            header, claims, signature = jwt.split(".")
            def decode(part):
                return base64.urlsafe_b64decode(part + "=" * (-len(part) % 4))
            self.assertEqual(json.loads(decode(header)), {"alg": "RS256", "typ": "JWT"})
            self.assertEqual(json.loads(decode(claims))["exp"], 4600)
            (Path(tmp) / "sig").write_bytes(decode(signature))
            (Path(tmp) / "data").write_text(f"{header}.{claims}")
            verify = subprocess.run(["openssl", "dgst", "-sha256", "-verify", public, "-signature", Path(tmp) / "sig",
                                     Path(tmp) / "data"], capture_output=True, text=True)
            self.assertIn("Verified OK", verify.stdout)


if __name__ == "__main__":
    unittest.main()
