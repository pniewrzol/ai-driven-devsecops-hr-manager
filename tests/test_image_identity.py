"""Offline regression for Docker's two image stores and running-container binding."""
import hashlib
import json
import unittest
from unittest.mock import patch
from types import SimpleNamespace
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts import g4_release, image_identity, verify_release

CONFIG = "sha256:" + "c" * 64
OTHER = "sha256:" + "d" * 64
MEDIA = "application/vnd.docker.distribution.manifest.v2+json"


def manifest(config=CONFIG, media_type=MEDIA):
    data = {"schemaVersion": 2, "mediaType": media_type, "config": {
        "mediaType": "application/vnd.docker.container.image.v1+json",
        "digest": config}, "layers": []}
    raw = json.dumps(data).encode()
    digest = "sha256:" + hashlib.sha256(raw).hexdigest()
    return raw, {"Id": digest, "Descriptor": {"digest": digest, "mediaType": media_type}}


class ImageIdentityTests(unittest.TestCase):
    def test_classic_id(self):
        with patch.object(image_identity, "read_manifest") as reader:
            self.assertEqual(image_identity.config_id({"Id": CONFIG}, OTHER), CONFIG)
            reader.assert_not_called()

    def test_verified_manifest_id(self):
        for media in (MEDIA, "application/vnd.oci.image.manifest.v1+json"):
            raw, image = manifest(media_type=media)
            with patch.object(image_identity, "read_manifest", return_value=raw) as reader:
                self.assertEqual(image_identity.config_id(image, image["Id"]), CONFIG)
                reader.assert_called_once_with(image["Id"])

    def test_fail_closed(self):
        raw, image = manifest()
        with patch.object(image_identity, "read_manifest", return_value=raw + b" "):
            with self.assertRaisesRegex(ValueError, "digest mismatch"):
                image_identity.config_id(image, image["Id"])
        with patch.object(image_identity, "read_manifest", side_effect=ValueError("missing")):
            with self.assertRaisesRegex(ValueError, "missing"):
                image_identity.config_id(image, image["Id"])
        for invalid in ({"Id": image["Id"]}, {**image, "Descriptor": {
                "digest": image["Id"], "mediaType": "application/vnd.oci.image.index.v1+json"}}):
            with self.assertRaisesRegex(ValueError, "single-image"):
                image_identity.config_id(invalid, image["Id"])
        with self.assertRaisesRegex(ValueError, "repository digest"):
            image_identity.config_id(image, OTHER)
        raw, image = manifest(config="not-a-digest")
        with patch.object(image_identity, "read_manifest", return_value=raw):
            with self.assertRaisesRegex(ValueError, "config descriptor"):
                image_identity.config_id(image, image["Id"])

    def test_local_content_reader_uses_only_known_sockets(self):
        digest = "sha256:" + "a" * 64
        with patch.object(image_identity.Path, "is_socket", return_value=True), \
                patch.object(image_identity.subprocess, "run", side_effect=[
                    SimpleNamespace(returncode=1), SimpleNamespace(returncode=0, stdout=b"raw")
                ]) as run:
            self.assertEqual(image_identity.read_manifest(digest), b"raw")
            self.assertEqual([call.args[0] for call in run.call_args_list], [
                ["ctr", "--address", address, "--namespace", "moby", "content", "get", digest]
                for address in image_identity.SOCKETS
            ])
        with patch.object(image_identity.Path, "is_socket", return_value=False):
            with self.assertRaisesRegex(ValueError, "socket access"):
                image_identity.read_manifest(digest)

    def test_preflight_binds_repo_digest_and_config(self):
        raw, image = manifest()
        ref = g4_release.REPOSITORY + "@" + image["Id"]
        image["RepoDigests"] = [ref]
        approved = {"app": {"image_id": CONFIG, "digest_ref": ref}}
        with patch.object(image_identity, "read_manifest", return_value=raw), \
                patch.object(g4_release.subprocess, "run",
                             return_value=SimpleNamespace(stdout=json.dumps([image]))):
            self.assertEqual(g4_release.check_images(approved), {"app": image["Id"]})
            approved["app"]["image_id"] = OTHER
            with self.assertRaisesRegex(ValueError, "differs"):
                g4_release.check_images(approved)
            approved["app"]["image_id"] = CONFIG
            image["RepoDigests"] = []
        with patch.object(g4_release.subprocess, "run",
                          return_value=SimpleNamespace(stdout=json.dumps([image]))):
            with self.assertRaisesRegex(ValueError, "repository digest mismatch"):
                g4_release.check_images(approved)

    def test_running_container_must_match_verified_image_and_ref(self):
        _, image = manifest()
        ref = g4_release.REPOSITORY + "@" + image["Id"]
        approved = {"app": {"image_id": CONFIG, "digest_ref": ref}}
        for running_id in (image["Id"], CONFIG):
            row = {"Config": {"Image": ref}, "Image": running_id,
                   "State": {"Running": True, "Health": {"Status": "healthy"}}}
            g4_release.check_container("app", row, approved, {"app": image["Id"]})
        for field, value in (("Image", OTHER), ("Config", {"Image": "latest"}),
                             ("State", {"Running": False}), ("State", {"Running": True})):
            row = {"Config": {"Image": ref}, "Image": image["Id"],
                   "State": {"Running": True, "Health": {"Status": "healthy"}}}
            row[field] = value
            with self.assertRaises(ValueError):
                g4_release.check_container("app", row, approved, {"app": image["Id"]})

    def test_publication_normalizes_ids_and_rejects_wrong_config(self):
        raw, image = manifest()
        bad_raw, bad_image = manifest(config=OTHER)
        revision = "a" * 40
        repository = "localhost:5000/demo"
        local_names = {local for local, _ in verify_release.IMAGES.values()}

        def inspect(ref):
            if ref in local_names:
                return image
            name = ref.removesuffix(":" + revision)
            selected = bad_image if fail and name.endswith("-caddy") else image
            return {**selected, "RepoDigests": [name + "@" + selected["Id"]]}

        for fail in (False, True):
            with TemporaryDirectory() as temp, \
                    patch.object(image_identity, "read_manifest", side_effect=lambda digest:
                                 bad_raw if digest == bad_image["Id"] else raw), \
                    patch.object(verify_release, "inspect_image", side_effect=inspect), \
                    patch.object(verify_release.subprocess, "run"):
                output = Path(temp) / "release.json"
                if fail:
                    with self.assertRaisesRegex(ValueError, "differs"):
                        verify_release.verify(repository, revision, output)
                    self.assertFalse(output.exists())
                else:
                    verify_release.verify(repository, revision, output)
                    self.assertTrue(all(i["image_id"] == CONFIG for i in
                                        json.loads(output.read_text())["images"].values()))


if __name__ == "__main__":
    unittest.main()
