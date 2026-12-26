"""Build the portable ChatGPT release from reviewed skills and a private baseline."""

import argparse
import hashlib
import io
import json
from pathlib import Path
import tempfile
import zipfile

from scripts.validate_skills import validate

ROOT = Path(__file__).resolve().parents[1]
BASE_SHA256 = "18e4544eb11f337aed433b9f1fe7e4c0dff5cfdd96ea5fc52ede43a80a1c6005"
VERSION = "0.1.11"
ONBOARDING = "skills/skysay-setup-and-test-agent/SKILL.md"
SKILLS = """appointment-reminders book-restaurant call-review check-availability
compare-service-quotes confirm-business-hours crm-calling customer-follow-ups
feedback-survey follow-up-case get-phone-number manage-appointment
omnichannel-support outbound-campaigns phone setup-and-test-agent
setup-receptionist test-and-review-agent""".split()
REFERENCES = ("campaigns", "phone-tasks", "workspace-operations", "transactions")


def encode(value):
    return (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode()


def skill_files(root):
    # Explicit inputs only. Never include a developer's stray files or follow links.
    for name in SKILLS:
        for path in ("SKILL.md", "agents/openai.yaml"):
            key = f"skills/skysay-{name}/{path}"
            yield key, root / key
    for name in REFERENCES:
        key = f"skills/skysay-phone/references/{name}.md"
        source = "distributions/openai/transactions.md" if name == "transactions" else key
        yield key, root / source


def package_files(root, baseline):
    if hashlib.sha256(baseline).hexdigest() != BASE_SHA256:
        raise ValueError("Expected the original private November 4 v0.1.10 release ZIP")
    with zipfile.ZipFile(io.BytesIO(baseline)) as archive:
        manifest = json.loads(archive.read("plugin.json"))
        mcp = json.loads(archive.read("mcp.json"))
        icon = archive.read("assets/icon.svg")

    listing_file = root / "distributions/openai/listing.json"
    if listing_file.resolve(strict=True) != listing_file:
        raise ValueError("Unexpected symlink in listing")
    listing = json.loads(listing_file.read_text(encoding="utf-8"))
    if set(listing) != {"shortDescription", "longDescription", "defaultPrompt", "capabilities"}:
        raise ValueError("Only listing copy may change the interface")
    manifest["version"] = VERSION
    manifest["description"] = listing["longDescription"].split("\n")[0]
    ext = manifest["extensions"]["com.openai"]
    ext["interface"].update(listing)
    ext["onboardingSkill"] = "./" + ONBOARDING
    ext["publication"]["release_notes"] = (
        "Adds 18 phone and communication skills, including guided setup. "
        "Updates the description, capability labels and prompts. Uses the existing "
        "Skysay connection. Number comparisons do not purchase a number. Calling, "
        "connected channels and CRM actions depend on workspace access and setup."
    )
    server = mcp["mcpServers"]["skysay"]
    settings = server.setdefault("extensions", {}).setdefault("com.openai", {})
    settings["auth"] = {
        "type": "oauth", "client": {"mode": "cimd"},
        "authorizationUrl": "https://api.skysay.ai/oauth/authorize",
        "tokenUrl": "https://api.skysay.ai/oauth/token",
    }

    files = {"plugin.json": encode(manifest), "mcp.json": encode(mcp), "assets/icon.svg": icon}
    for key, path in skill_files(root):
        if path.resolve(strict=True) != path:
            raise ValueError(f"Unexpected symlink in {key}")
        files[key] = path.read_bytes()
    # Check what actually ships, including sibling links and the client-specific policy.
    with tempfile.TemporaryDirectory() as tmp:
        for key, data in files.items():
            dest = Path(tmp) / key
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data)
        errors = validate(Path(tmp))
        if errors:
            raise ValueError("\n".join(errors))
    return files


def build(root, baseline, output):
    root = root.resolve()
    if any(path.resolve().is_relative_to(root) for path in (baseline, output)):
        raise ValueError("Keep both ZIPs outside this repository")
    files = package_files(root, baseline.read_bytes())
    # Fixed timestamps and order. Never overwrite an earlier candidate.
    with zipfile.ZipFile(output, "x") as archive:
        for key, data in sorted(files.items()):
            info = zipfile.ZipInfo(key)
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            archive.writestr(info, data, compress_type=zipfile.ZIP_DEFLATED)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    build(ROOT, args.baseline, args.output)
    print(f"{VERSION}: {len(SKILLS)} skills, sha256={hashlib.sha256(args.output.read_bytes()).hexdigest()}")
