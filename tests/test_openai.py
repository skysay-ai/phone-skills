"""Exercise portable packaging without an account or any private release data."""

import hashlib
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from scripts import build_openai as package
from scripts.validate_skills import validate


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.directory = Path(temp.name).resolve()
        self.root = self.directory / "source"
        for name in ("skills", "distributions"):
            shutil.copytree(package.ROOT / name, self.root / name)
        self.base = self.directory / "original.zip"
        self.output = self.directory / "new.zip"
        server = {"url": "https://api.skysay.ai/mcp/openai", "type": "streamable-http",
                  "extensions": {"test.sibling": {"keep": True}, "com.openai": {"keep": True}}}
        self.review = {"test_cases": {"positive": [], "negative": []}}
        original = {"name": "skysay", "version": "0.1.10", "extensions": {
            "com.openai": {"interface": {"developerName": "Skysay"},
                           "publication": {}, "review": self.review}}}
        with ZipFile(self.base, "w") as archive:
            archive.writestr("plugin.json", json.dumps(original))
            archive.writestr("mcp.json", json.dumps({"mcpServers": {"skysay": server}}))
            archive.writestr("assets/icon.svg", b"<svg/>")
        digest = hashlib.sha256(self.base.read_bytes()).hexdigest()
        pinned = patch.object(package, "BASE_SHA256", digest)
        pinned.start()
        self.addCleanup(pinned.stop)

    def test_inventory_connection_and_listing(self):
        (self.root / "skills/skysay-phone/references/private.md").write_text("private")
        package.build(self.root, self.base, self.output)
        with ZipFile(self.output) as archive:
            self.assertIsNone(archive.testzip())
            paths = set(archive.namelist())
            expected = {p.relative_to(self.root).as_posix()
                        for p in (self.root / "skills").glob("*/SKILL.md")}
            self.assertEqual(len(expected), 18)
            self.assertEqual({p for p in paths if p.endswith("/SKILL.md")}, expected)
            self.assertEqual(len(paths), 43)
            self.assertFalse(any("private" in path for path in paths))
            plugin = json.loads(archive.read("plugin.json"))
            self.assertEqual((plugin["name"], plugin["version"]), ("skysay", "0.1.11"))
            ext = plugin["extensions"]["com.openai"]
            self.assertEqual(ext["review"], self.review)
            self.assertIn(ext["onboardingSkill"].removeprefix("./"), expected)
            ui = ext["interface"]
            self.assertEqual(ui["developerName"], "Skysay")
            self.assertTrue(0 < len(ui["shortDescription"]) <= 30)
            self.assertTrue(0 < len(ui["longDescription"]) <= 4000)
            for key, count, limit in (("capabilities", 20, 120), ("defaultPrompt", 3, 128)):
                rows = ui[key]
                self.assertTrue(0 < len(rows) <= count)
                self.assertEqual(len(rows), len(set(rows)))
                self.assertTrue(all(0 < len(row) <= limit for row in rows))
            servers = json.loads(archive.read("mcp.json"))["mcpServers"]
            self.assertEqual(list(servers), ["skysay"])
            server = servers["skysay"]
            self.assertEqual(server["url"], "https://api.skysay.ai/mcp/openai")
            self.assertNotIn("headers", server)
            self.assertEqual(server["extensions"]["test.sibling"], {"keep": True})
            self.assertTrue(server["extensions"]["com.openai"]["keep"])
            auth = server["extensions"]["com.openai"]["auth"]
            self.assertEqual(auth["type"], "oauth")
            self.assertEqual(auth["client"], {"mode": "cimd"})
            self.assertEqual(auth["authorizationUrl"], "https://api.skysay.ai/oauth/authorize")
            self.assertEqual(auth["tokenUrl"], "https://api.skysay.ai/oauth/token")
            for path in paths:
                if path.startswith("skills/"):
                    self.assertNotRegex(archive.read(path), rb"\b(request_number|confirm_number_request|create_wallet_topup|create_topup_checkout)\b")
            self.assertEqual(archive.read("skills/skysay-phone/references/transactions.md"),
                             (self.root / "distributions/openai/transactions.md").read_bytes())

    def test_reproducibility_and_overwrite_guard(self):
        package.build(self.root, self.base, self.output)
        other = self.directory / "other.zip"
        package.build(self.root, self.base, other)
        self.assertEqual(other.read_bytes(), self.output.read_bytes())
        with self.assertRaises(FileExistsError):
            package.build(self.root, self.base, self.output)
        with self.assertRaises(ValueError):
            package.build(self.root, self.base, self.root / "out.zip")

    def test_rejects_unexpected_baseline(self):
        self.base.write_bytes(b"not the approved ZIP")
        with self.assertRaisesRegex(ValueError, "original private"):
            package.build(self.root, self.base, self.output)
        self.assertFalse(self.output.exists())

    def test_rejects_symlinked_resource(self):
        entry = self.root / "skills/skysay-phone/SKILL.md"
        entry.rename(self.directory / "outside")
        entry.symlink_to(self.directory / "outside")
        with self.assertRaisesRegex(ValueError, "symlink"):
            package.build(self.root, self.base, self.output)

    def test_reference_must_resolve_in_the_actual_archive(self):
        skill = self.root / "skills/skysay-phone"
        (skill / "local.md").write_text("Local notes")
        with (skill / "SKILL.md").open("a") as doc:
            doc.write("\n[Local notes](local.md)\n")
        self.assertEqual(validate(self.root), [])
        with self.assertRaisesRegex(ValueError, "missing local reference"):
            package.build(self.root, self.base, self.output)

    def test_market_and_vendor_regressions(self):
        # Sentinels from example prompts are test inputs, never a runtime allowlist.
        for path in (self.root / "skills").rglob("*"):
            if path.suffix in {".md", ".yaml"}:
                self.assertNotRegex(path.read_text(),
                                    r"\b(?:US|(?i:UK|United Kingdom|United States|Zoho|HubSpot|HighLevel|Twilio|Pipedrive))\b"
                                    r"|\b(?:start|log)_(?:zoho|close|highlevel)_call\b",
                                    str(path))
