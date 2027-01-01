#!/usr/bin/env python3
"""Exercise local HTTPS certificate creation and browser trust with fixtures."""

#
# Usage:
#   From the repository root on the Docker host or in the PHP development container:
#     make lint-workflows
#     make test-local-certificates
#   To run only this suite from the repository root inside the container:
#     python3 scripts/docker/tests/local-certificates-test.py
#
# Details:
#   Certificates are created in temporary directories with the real OpenSSL.
#   Docker, certutil and operating system commands are mocked; no browser or
#   system certificate store is changed.
#
# Callers:
#   Makefile:
#     - `test-local-certificates` target.
#   Scripts:
#     - `scripts/checks/lint-workflows.sh` loads this suite through
#       `scripts/tests/run-workflow-tests.py`.

from base64 import b64decode
from pathlib import Path
import re
import shutil
import stat
import subprocess
import tempfile
import unittest

import yaml


ROOT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "docker/nginx/ssl/create-keys.sh"
FILES = ("rootCA.key", "rootCA.pem", "tls.crt", "tls.key")
DAY = 24 * 60 * 60


class LocalCertificateTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="local-certificates-")
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.directory = self.root / "local"

    def create(self) -> str:
        result = subprocess.run(
            ["bash", str(SCRIPT), str(self.directory)],
            text=True, capture_output=True, check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout

    def openssl(self, *args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["openssl", *args], cwd=self.directory, text=True, capture_output=True, check=check,
        )

    def contents(self) -> dict[str, bytes]:
        return {name: (self.directory / name).read_bytes() for name in FILES}

    def valid_after(self, name: str, days: int) -> bool:
        return self.openssl(
            "x509", "-in", name, "-noout", "-checkend", str(days * DAY), check=False,
        ).returncode == 0

    def sign(self, subject_alt_name: str, output: str, days: int = 825) -> None:
        """Sign a certificate with the local CA key, as someone holding the key could."""
        extensions = self.root / "extensions.cnf"
        extensions.write_text(f"subjectAltName = {subject_alt_name}\n", encoding="utf-8")
        request = self.root / "request.csr"
        self.openssl("req", "-new", "-key", "tls.key", "-subj", "/CN=Test", "-out", str(request))
        self.openssl(
            "x509", "-req", "-in", str(request), "-CA", "rootCA.pem", "-CAkey", "rootCA.key",
            "-set_serial", "1", "-days", str(days), "-extfile", str(extensions), "-out", output,
        )

    def verify(self, certificate: str, *args: str) -> bool:
        return self.openssl(
            "verify", "-x509_strict", "-purpose", "sslserver", "-CAfile", "rootCA.pem",
            *args, certificate, check=False,
        ).returncode == 0

    def test_creates_a_trusted_certificate_for_local_addresses(self):
        output = self.create()

        self.assertIn("rootCA.pem", output)
        self.assertEqual(sorted(path.name for path in self.directory.iterdir()), sorted(FILES))
        for args in (
            ("-verify_hostname", "localhost"),
            ("-verify_hostname", "app.localhost"),
            ("-verify_ip", "127.0.0.1"),
            ("-verify_ip", "::1"),
        ):
            with self.subTest(args=args):
                self.assertTrue(self.verify("tls.crt", *args))
        self.assertFalse(self.verify("tls.crt", "-verify_hostname", "example.com"))

    def test_reports_the_ca_path_relative_to_the_project(self):
        source = self.root / "project/docker/nginx/ssl"
        source.mkdir(parents=True)
        for name in ("create-keys.sh", "openssl.cnf"):
            shutil.copy(SCRIPT.parent / name, source)

        result = subprocess.run(
            ["bash", str(source / "create-keys.sh")], text=True, capture_output=True, check=True,
        )

        self.assertIn("local CA: docker/nginx/ssl/local/rootCA.pem\n", result.stdout)
        self.assertTrue((source / "local/rootCA.pem").exists())

    def test_keys_are_readable_only_by_the_owner(self):
        self.create()

        for name in ("rootCA.key", "tls.key"):
            with self.subTest(name=name):
                mode = stat.S_IMODE((self.directory / name).stat().st_mode)
                self.assertEqual(mode, 0o600)

    def test_ca_is_long_lived_and_certificate_stays_within_the_apple_limit(self):
        self.create()

        self.assertTrue(self.valid_after("rootCA.pem", 9999))
        self.assertTrue(self.valid_after("tls.crt", 820))
        self.assertFalse(self.valid_after("tls.crt", 825))

    def test_ca_cannot_be_used_for_other_addresses(self):
        self.create()

        for name in ("DNS:example.com", "DNS:localhost.example.com", "IP:192.168.1.1",
                     "IP:2001:db8::1", "DNS:localhost,DNS:example.com"):
            with self.subTest(name=name):
                self.sign(name, "other.crt")
                self.assertFalse(self.verify("other.crt"))
        self.sign("DNS:localhost", "other.crt")
        self.assertTrue(self.verify("other.crt"))

    def test_valid_certificates_are_kept(self):
        self.create()
        before = self.contents()

        self.assertEqual(self.create(), "")
        self.assertEqual(self.contents(), before)

    def test_expiring_certificate_is_renewed_with_the_same_ca(self):
        self.create()
        self.sign("DNS:localhost", "tls.crt", days=10)
        before = self.contents()

        self.create()

        after = self.contents()
        self.assertNotEqual(after["tls.crt"], before["tls.crt"])
        self.assertEqual(after["rootCA.pem"], before["rootCA.pem"])
        self.assertEqual(after["rootCA.key"], before["rootCA.key"])
        self.assertTrue(self.valid_after("tls.crt", 820))
        self.assertTrue(self.verify("tls.crt", "-verify_hostname", "localhost"))

    def test_missing_files_are_repaired(self):
        for name in FILES:
            with self.subTest(name=name):
                self.create()
                before = self.contents()
                (self.directory / name).unlink()

                self.create()

                self.assertTrue(self.verify("tls.crt", "-verify_hostname", "localhost"))
                self.assertEqual(
                    self.contents()["rootCA.pem"] == before["rootCA.pem"],
                    name.startswith("tls."),
                )

    def test_mismatching_key_is_replaced(self):
        self.create()
        self.openssl("genpkey", "-algorithm", "EC", "-pkeyopt",
                     "ec_paramgen_curve:prime256v1", "-out", "tls.key")

        self.create()

        self.assertEqual(
            self.openssl("pkey", "-in", "tls.key", "-pubout").stdout,
            self.openssl("x509", "-in", "tls.crt", "-pubkey", "-noout").stdout,
        )

    def test_no_private_key_is_tracked_and_local_files_are_ignored(self):
        tracked = subprocess.run(
            ["git", "ls-files", "--", "docker/nginx/ssl"],
            cwd=ROOT, text=True, capture_output=True, check=True,
        ).stdout.split()

        self.assertEqual(
            [name for name in tracked if (ROOT / name).exists()
             and "PRIVATE KEY" in (ROOT / name).read_text(encoding="utf-8")],
            [],
        )
        self.assertIn("/docker/nginx/ssl/local/", (ROOT / ".gitignore").read_text().splitlines())
        self.assertIn("/docker/nginx/ssl/", (ROOT / ".dockerignore").read_text().splitlines())


class ComposeTests(unittest.TestCase):
    """Nginx reads the certificate when it starts, so it must exist before that."""

    def setUp(self):
        self.services = yaml.safe_load((ROOT / "compose.yaml").read_text())["services"]

    def test_nginx_waits_for_the_certificates(self):
        self.assertEqual(
            self.services["nginx"]["depends_on"]["certificates"],
            {"condition": "service_completed_successfully"},
        )
        self.assertIn("docker/nginx/ssl/create-keys.sh", self.services["certificates"]["entrypoint"][-1])

    def test_nginx_mounts_a_directory_that_always_exists(self):
        # Docker would create a missing directory as root before the service runs.
        self.assertIn("./docker/nginx/ssl/:/etc/nginx/ssl/:ro", self.services["nginx"]["volumes"])

        config = (ROOT / "docker/nginx/nginx-dev.conf").read_text()

        for name in ("tls.crt", "tls.key"):
            self.assertIn(f" /etc/nginx/ssl/local/{name};", config)

    def test_certificates_use_the_image_and_user_of_php(self):
        php = self.services["php"]
        certificates = self.services["certificates"]

        for name in ("image", "user"):
            self.assertEqual(certificates[name], php[name])

        self.assertNotIn("build", certificates)


class TrustTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="trust-ca-")
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.home = self.root / "home"
        self.bin = self.root / "bin"
        self.log = self.root / "log"
        self.project = self.root / "project"
        source = self.project / "docker/nginx/ssl"
        (source / "local").mkdir(parents=True)
        self.home.mkdir()
        self.bin.mkdir()
        shutil.copy(SCRIPT.parent / "trust-ca.sh", source)
        self.ca = source / "local/rootCA.pem"
        self.ca.write_text("CA\n", encoding="utf-8")
        for name in ("bash", "cat", "dirname", "mkdir"):
            (self.bin / name).symlink_to(shutil.which(name) or name)
        self.system("Linux")

    def command(self, name: str, body: str = "") -> None:
        path = self.bin / name
        path.write_text(
            f'#!/usr/bin/env bash\nprintf "%s\\n" "{name} $*" >> "{self.log}"\n{body}\n',
            encoding="utf-8",
        )
        path.chmod(0o755)

    def system(self, name: str) -> None:
        path = self.bin / "uname"
        path.write_text(f"#!/usr/bin/env bash\necho {name}\n", encoding="utf-8")
        path.chmod(0o755)

    def database(self, name: str) -> Path:
        path = self.home / name
        path.mkdir(parents=True)
        (path / "cert9.db").touch()
        return path

    def trust(self, **environment: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["bash", str(self.project / "docker/nginx/ssl/trust-ca.sh")],
            env={"PATH": f"{self.bin}:/nonexistent", "HOME": str(self.home), **environment},
            executable=shutil.which("bash"), text=True, capture_output=True, check=False,
        )

    def calls(self) -> list[str]:
        return self.log.read_text(encoding="utf-8").splitlines() if self.log.exists() else []

    def certutil(self) -> None:
        # Delete succeeds once, as if a previous CA was trusted.
        self.command("certutil", f"""
if [[ "$3" == -D ]]; then
  [[ -e "{self.root}/deleted" ]] && exit 1
  printf "" > "{self.root}/deleted"
elif [[ "$3" == -A ]]; then
  cat >> "{self.log}"
fi""")

    def test_requires_an_existing_ca(self):
        self.ca.unlink()
        self.certutil()

        result = self.trust()

        self.assertEqual(result.returncode, 1)
        self.assertIn("Run make start first", result.stderr)
        self.assertEqual(self.calls(), [])

    def test_linux_replaces_the_ca_in_every_browser_database(self):
        self.certutil()
        databases = [self.database(name) for name in (
            ".pki/nssdb", ".local/share/pki/nssdb", ".mozilla/firefox/a b.default",
            "snap/firefox/common/.mozilla/firefox/c.default",
        )]
        (self.home / ".mozilla/firefox/Crash Reports").mkdir()

        result = self.trust()

        self.assertEqual(result.returncode, 0, result.stderr)
        name = "Symfony Flex Backend local CA"
        self.assertEqual(
            [call for call in self.calls() if " -A " in call],
            [f"certutil -d sql:{path} -A -n {name} -t C,, -a" for path in databases],
        )
        self.assertEqual(self.calls().count("CA"), len(databases))
        self.assertEqual(self.calls()[0], f"certutil -d sql:{databases[0]} -D -n {name}")

    def test_linux_creates_a_database_when_there_is_none(self):
        self.certutil()

        result = self.trust()

        self.assertEqual(result.returncode, 0, result.stderr)
        database = self.home / ".pki/nssdb"
        self.assertTrue(database.is_dir())
        self.assertEqual(self.calls()[0], f"certutil -d sql:{database} -N --empty-password")

    def test_linux_uses_the_development_image_without_certutil(self):
        database = self.database(".pki/nssdb")
        self.command("docker", 'case "$*" in *" -D "*) exit 1 ;; esac')

        result = self.trust()

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(
            f"docker compose run --rm --no-deps -T -v {database}:/nssdb --entrypoint certutil "
            "php -d sql:/nssdb -A -n Symfony Flex Backend local CA -t C,, -a",
            self.calls(),
        )

    def test_linux_explains_an_outdated_development_image(self):
        self.database(".pki/nssdb")
        self.command("docker", "exit 127")

        result = self.trust()

        self.assertEqual(result.returncode, 1)
        self.assertIn("make start-build", result.stderr)

    def test_prints_a_windows_command_when_the_browser_can_be_elsewhere(self):
        self.certutil()
        subprocess.run(
            ["bash", str(SCRIPT), str(self.ca.parent)], capture_output=True, check=True,
        )
        certificate = subprocess.run(
            ["openssl", "x509", "-in", str(self.ca), "-outform", "DER"],
            capture_output=True, check=True,
        ).stdout

        self.assertNotIn("PowerShell", self.trust().stdout)
        remote = self.trust(USER="developer", SSH_CONNECTION="192.0.2.1 50000 192.0.2.2 22")
        self.command("systemd-detect-virt")
        for result in (remote, self.trust(USER="developer")):
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("Trusted in", result.stdout)
            self.assertNotIn("PRIVATE KEY", result.stdout)
            command = re.search(r'^\$f=.*FromBase64String\("([^"]+)"\).*$', result.stdout, re.M)
            assert command is not None
            self.assertEqual(b64decode(command[1], validate=True), certificate)
            self.assertEqual(
                command[0].replace(command[1], "CA"),
                '$f="$env:TEMP\\symfony-flex-backend-ca.cer"; '
                '[IO.File]::WriteAllBytes($f, [Convert]::FromBase64String("CA")); '
                "certutil -user -addstore Root $f; Remove-Item $f",
            )
            self.assertIn(
                f'\nscp "developer@VM:{self.ca}" .; certutil -user -addstore Root rootCA.pem\n',
                result.stdout,
            )

    def test_prints_the_windows_command_with_an_outdated_development_image(self):
        self.database(".pki/nssdb")
        self.command("docker", "exit 127")
        self.command("systemd-detect-virt")

        result = self.trust()

        self.assertEqual(result.returncode, 1)
        self.assertIn("make start-build", result.stderr)
        self.assertIn("PowerShell", result.stdout)

    def test_physical_computer_does_not_print_a_windows_command(self):
        self.certutil()
        self.command("systemd-detect-virt", "exit 1")

        self.assertNotIn("PowerShell", self.trust().stdout)

    def test_macos_uses_the_login_keychain(self):
        self.system("Darwin")
        self.command("security")

        self.assertEqual(self.trust().returncode, 0)
        self.assertEqual(self.calls(), [
            "security add-trusted-cert -r trustRoot "
            f"-k {self.home}/Library/Keychains/login.keychain-db {self.ca}",
        ])

    def test_windows_uses_the_user_store(self):
        self.command("certutil.exe")
        for system, converter, environment in (
            ("Linux", "wslpath", {"WSL_DISTRO_NAME": "Ubuntu"}), ("MINGW64_NT-10.0", "cygpath", {}),
        ):
            with self.subTest(system=system):
                self.log.unlink(missing_ok=True)
                self.system(system)
                self.command(converter, "echo 'C:\\rootCA.pem'")

                self.assertEqual(self.trust(**environment).returncode, 0)
                self.assertEqual(
                    self.calls()[-1], "certutil.exe -user -addstore Root C:\\rootCA.pem",
                )


if __name__ == "__main__":
    unittest.main()
