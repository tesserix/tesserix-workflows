from __future__ import annotations

import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = ROOT / ".github" / "workflows"
EXAMPLES = ROOT / "examples"
REUSABLE_WORKFLOWS = {
    "ci.yml",
    "container-ci.yml",
    "container-release.yml",
    "expo-eas-build.yml",
    "expo-ci.yml",
    "expo-ios-release.yml",
    "go-ci.yml",
    "nextjs-ci.yml",
    "python-ci.yml",
    "python-baked-deps-ci.yml",
    "rust-ci.yml",
    "secret-scan.yml",
}


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


class ReusableWorkflowContract(unittest.TestCase):
    def assert_workflow_contains(self, name: str, *guarantees: str) -> None:
        workflow = read(WORKFLOWS / name)
        for guarantee in guarantees:
            with self.subTest(workflow=name, guarantee=guarantee):
                self.assertIn(guarantee, workflow)

    def test_repository_exposes_only_global_reusable_workflow_names(self) -> None:
        actual = {
            path.name
            for path in WORKFLOWS.glob("*.yml")
            if path.name != "validate.yml"
        }
        self.assertEqual(REUSABLE_WORKFLOWS, actual)

    def test_reusable_workflows_do_not_embed_product_names(self) -> None:
        forbidden = re.compile(
            r"\b(?:fanzone|homechef|kora|mark8ly|vehicle[- ]rental)\b",
            re.IGNORECASE,
        )
        for name in REUSABLE_WORKFLOWS:
            with self.subTest(workflow=name):
                self.assertNotRegex(read(WORKFLOWS / name), forbidden)

    def test_every_reusable_workflow_fails_closed(self) -> None:
        for name in REUSABLE_WORKFLOWS:
            workflow = read(WORKFLOWS / name)
            with self.subTest(workflow=name):
                self.assertIn("workflow_call:", workflow)
                self.assertNotIn("continue-on-error", workflow)
                self.assertNotIn("secrets: inherit", workflow)
                self.assertNotRegex(workflow, r"\b(?:build|lint|test|run)_command:")

    def test_go_workflow_enforces_the_complete_language_gate(self) -> None:
        self.assert_workflow_contains(
            "go-ci.yml",
            "actions/setup-go@",
            "gofmt -l .",
            "go mod verify",
            "go vet ./...",
            "go build ./...",
            "go test -race",
            "govulncheck ./...",
            "coverage_min_lines",
        )

    def test_nextjs_supports_locked_pnpm_without_weakening_gates(self) -> None:
        self.assert_workflow_contains(
            "nextjs-ci.yml", "package_manager:", "pnpm_version:",
            "pnpm install --frozen-lockfile", "pnpm audit --prod --audit-level=high",
            "pnpm run format:check", "pnpm run lint", "pnpm test",
            "pnpm run check-types", "pnpm run build", "Validate package manager",
        )

    def test_go_postgres_is_optional_and_bootstrap_output_is_scoped(self) -> None:
        self.assert_workflow_contains(
            "go-ci.yml", "database_enabled:", "database_setup_script:",
            "database_environment_prefix:", "Prepare database",
            "inputs.database_enabled && inputs.database_image || ''",
            "^${ENVIRONMENT_PREFIX}[A-Z0-9_]+$", "go test -race -p 1",
        )

    def test_python_workflow_enforces_the_complete_language_gate(self) -> None:
        self.assert_workflow_contains(
            "python-ci.yml",
            "actions/setup-python@",
            "astral-sh/setup-uv@",
            "package_read_token:",
            "GIT_CONFIG_KEY_0:",
            "secrets.package_read_token",
            "uv sync --locked --all-extras --dev",
            "ruff format --check",
            "ruff check",
            "mypy --strict",
            "pytest --cov",
            "--cov-fail-under",
            "pip-audit",
            "uv build",
        )
        self.assertRegex(
            read(WORKFLOWS / "ci.yml"),
            r"(?s)  python:.*?secrets:\s+package_read_token: "
            r"\$\{\{ secrets\.package_read_token \}\}.*?\n\n  rust:",
        )

    def test_baked_dependency_python_workflow_validates_image_before_quality_job(self) -> None:
        workflow = read(WORKFLOWS / "python-baked-deps-ci.yml")
        self.assert_workflow_contains(
            "python-baked-deps-ci.yml",
            "container_image:",
            "Validate immutable container image",
            "needs: preflight",
            "image: ${{ inputs.container_image }}",
            "options: --user root",
            "uv sync --frozen --inexact",
            "ruff format --check",
            "ruff check",
            "mypy --strict",
            "pytest --cov",
            "--cov-fail-under",
            "pip-audit",
            "uv build",
        )
        self.assertIn("@sha256:[a-f0-9]{64}$", workflow)
        self.assertNotRegex(workflow, r"\b(?:build|lint|test|run)_command:")

    def test_rust_workflow_enforces_quality_and_optional_database_coverage(
        self,
    ) -> None:
        self.assert_workflow_contains(
            "rust-ci.yml",
            "cargo fmt --all --check",
            "cargo clippy --workspace --all-targets -- -D warnings",
            "cargo build --workspace --all-features",
            "cargo test --workspace --all-features",
            "cargo audit",
            "cargo llvm-cov --workspace --all-features",
            "database_enabled",
            "database_image",
            "database_setup_script",
            "--include-ignored",
            "coverage_min_lines",
        )
        self.assertNotIn("RUSTSEC-", read(WORKFLOWS / "rust-ci.yml"))

    def test_rust_poppler_is_opt_in_for_both_runners(self) -> None:
        workflow = read(WORKFLOWS / "rust-ci.yml")
        self.assertRegex(workflow, r"(?s)poppler_enabled:.*?type: boolean.*?default: false")
        self.assertEqual(workflow.count("if: ${{ inputs.poppler_enabled }}"), 2)
        self.assertEqual(workflow.count("sudo apt-get install -y poppler-utils"), 2)

    def test_rust_workflow_installs_protoc_only_through_a_boolean_gate(self) -> None:
        workflow = read(WORKFLOWS / "rust-ci.yml")

        self.assertIn("protoc_enabled:", workflow)
        self.assertEqual(workflow.count("if: ${{ inputs.protoc_enabled }}"), 2)
        self.assertEqual(workflow.count("sudo apt-get install -y protobuf-compiler"), 2)
        self.assertNotIn("apt_packages:", workflow)

    def test_nextjs_workflow_enforces_the_complete_framework_gate(self) -> None:
        self.assert_workflow_contains(
            "nextjs-ci.yml",
            "actions/setup-node@",
            "npm ci",
            "legacy_peer_dependencies:",
            "npm ci --legacy-peer-deps",
            "npm run format:check",
            "npm run lint",
            "npm test",
            "npm run check-types",
            "audit_workspaces:",
            "NPM_AUDIT_WORKSPACES",
            "--workspace=$workspace",
            "npm audit --audit-level=high --omit=dev",
            "npm run build",
        )

    def test_expo_workflow_enforces_mobile_quality_without_arbitrary_commands(
        self,
    ) -> None:
        self.assert_workflow_contains(
            "expo-ci.yml",
            "npx expo customize tsconfig.json",
            "npx tsc --noEmit",
            "expo-doctor@${EXPO_DOCTOR_VERSION}",
            "npm run lint",
            "npm test",
            "pnpm run lint",
            "LINT_SUPPRESSIONS_PATH",
            "--prune-suppressions",
            "lint_suppressions_path:",
            "pnpm test",
            'npx --yes "audit-ci@${AUDIT_CI_VERSION}"',
            '--package-manager "$PACKAGE_MANAGER"',
            "AUDIT_CONFIG_PATH",
            "audit_ci_version:",
            "audit_config_path:",
            "package_manager:",
            "workspace_filter:",
            "workspace_dependencies_build_enabled:",
            "Build workspace dependencies",
            'pnpm --filter "${WORKSPACE_FILTER}^..." --if-present build',
        )

    def test_eas_build_workflow_queues_a_pinned_noninteractive_cloud_build(
        self,
    ) -> None:
        self.assert_workflow_contains(
            "expo-eas-build.yml",
            "expo/expo-github-action@",
            "eas-version: ${{ inputs.eas_cli_version }}",
            "eas build",
            '--platform "$PLATFORM"',
            '--profile "$PROFILE"',
            "--non-interactive",
            "--no-wait",
            "--auto-submit",
            "package_manager:",
            "workspace_filter:",
            "expo_token:",
        )

    def test_ios_release_builds_and_submits_the_exact_local_artifact(self) -> None:
        workflow = read(WORKFLOWS / "expo-ios-release.yml")
        self.assert_workflow_contains(
            "expo-ios-release.yml",
            "runs-on: ${{ inputs.runner }}",
            "default: macos-26",
            "maxim-lobanov/setup-xcode@",
            "xcode-version: ${{ inputs.xcode_version }}",
            "Assert no .env leaked into the checkout",
            "ASC_SECRET_COUNT",
            "SENTRY_AUTH_TOKEN",
            "eas build",
            "--platform ios",
            "--local",
            '--output "$RUNNER_TEMP/app.ipa"',
            'test -s "$RUNNER_TEMP/app.ipa"',
            "eas submit",
            '--path "$RUNNER_TEMP/app.ipa"',
            "--non-interactive",
        )
        self.assertNotIn("--latest", workflow)
        self.assertNotIn("actions/upload-artifact@", workflow)

    def test_container_workflows_build_smoke_scan_and_release_by_digest(self) -> None:
        self.assert_workflow_contains(
            "container-ci.yml",
            "fromJSON(needs.validate_images.outputs.images)",
            "docker/build-push-action@",
            "Smoke test image",
            "SMOKE_ENVIRONMENT_FILE",
            "--env-file \"$SMOKE_ENVIRONMENT_FILE\"",
            "aquasecurity/trivy-action@",
            "severity: CRITICAL,HIGH",
            "exit-code: 1",
            "target: ${{ matrix.target }}",
            "dev.tesserix.source.root=${{ matrix.source_root }}",
            "trivyignores: ${{ matrix.trivy_ignore_file }}",
            "PACKAGE_READ_TOKEN=${{ secrets.package_read_token }}",
            "APPLICATION_BUILD_SECRET=${{ secrets.application_build_secret }}",
            "REUSABLE_BUILD_CACHE_FP",
            "REUSABLE_PUBLIC_BUILD_ARG_8=${{ secrets.public_build_arg_8 }}",
        )
        self.assert_workflow_contains(
            "container-release.yml",
            "fromJSON(inputs.images)",
            "push: true",
            "sbom: true",
            "provenance: mode=max",
            "Smoke test published image",
            "SMOKE_ENVIRONMENT_FILE",
            "--env-file \"$SMOKE_ENVIRONMENT_FILE\"",
            "steps.build.outputs.digest",
            "cosign sign --yes",
            "target: ${{ matrix.target }}",
            "dev.tesserix.source.root=${{ matrix.source_root }}",
            "trivyignores: ${{ matrix.trivy_ignore_file }}",
            "PACKAGE_READ_TOKEN=${{ secrets.package_read_token }}",
            "APPLICATION_BUILD_SECRET=${{ secrets.application_build_secret }}",
            "REUSABLE_BUILD_CACHE_FP",
            "REUSABLE_PUBLIC_BUILD_ARG_8=${{ secrets.public_build_arg_8 }}",
        )
        self.assertNotIn(
            "REUSABLE_BUILD_SECRET_FP", read(WORKFLOWS / "container-ci.yml")
        )
        self.assertNotIn(
            "REUSABLE_BUILD_SECRET_FP", read(WORKFLOWS / "container-release.yml")
        )

    def test_container_ci_preflights_the_dynamic_image_matrix(self) -> None:
        self.assert_workflow_contains(
            "container-ci.yml",
            "validate_images:",
            "name: Container contract",
            "images must be a non-empty JSON array",
            "then {include: .}",
            "needs: validate_images",
            "fromJSON(needs.validate_images.outputs.images)",
        )

    def test_published_images_carry_a_build_time_that_moves(self) -> None:
        """A cache-hit build must not publish a stale `created` timestamp.

        BuildKit inherits the image config's `created` from cache, so a
        commit that changes no code for an image -- a base repin, a
        dependency bump -- publishes a new digest carrying an old build
        time. Anything that ranks images by build time (Kargo's
        `NewestBuild`, image-updater policies) then ranks the new image
        BELOW an older one and silently stops deploying.

        The committer date is the right source: identical across a rerun
        of the same commit, strictly increasing along main.
        """
        self.assert_workflow_contains(
            "container-release.yml",
            "SOURCE_DATE_EPOCH: ${{ steps.sha.outputs.epoch }}",
            'echo "epoch=$(git log -1 --format=%ct HEAD)" >> "$GITHUB_OUTPUT"',
        )
        # `date +%s` would break rerun-identity: the same commit rebuilt
        # would claim a different build time every run.
        self.assertNotIn(
            "SOURCE_DATE_EPOCH: ${{ github.run_id }}",
            read(WORKFLOWS / "container-release.yml"),
        )

    def test_secret_scan_is_a_single_reusable_gate(self) -> None:
        self.assert_workflow_contains(
            "secret-scan.yml",
            "fetch-depth: 0",
            "sha256sum -c -",
            ".gitleaks-baseline.json",
            "--baseline-path",
            "gitleaks git . --no-banner --redact",
        )
        self.assertNotIn("gitleaks dir", read(WORKFLOWS / "secret-scan.yml"))

    def test_orchestrator_composes_capabilities_and_has_one_stable_gate(self) -> None:
        self.assert_workflow_contains(
            "ci.yml",
            "./.github/workflows/go-ci.yml",
            "./.github/workflows/python-ci.yml",
            "./.github/workflows/rust-ci.yml",
            "./.github/workflows/nextjs-ci.yml",
            "./.github/workflows/expo-ci.yml",
            "./.github/workflows/container-ci.yml",
            "./.github/workflows/secret-scan.yml",
            "name: CI gate",
            "needs.*.result",
            "nextjs_legacy_peer_dependencies:",
            "nextjs_audit_workspaces:",
            "expo_enabled:",
            "expo_package_manager:",
            "expo_workspace_filter:",
            "expo_workspace_dependencies_build_enabled:",
            "expo_audit_config_path:",
            "expo_lint_suppressions_path:",
            "container_registry_token:",
            "package_read_token: ${{ secrets.package_read_token }}",
            "container_application_build_secret:",
            "container_public_build_arg_8:",
        )

    def test_external_actions_are_pinned_to_full_commit_shas(self) -> None:
        for path in WORKFLOWS.glob("*.yml"):
            for line in read(path).splitlines():
                match = re.search(r"\buses:\s+([^\s#]+)", line)
                if not match:
                    continue
                reference = match.group(1)
                if reference.startswith("./") or reference.startswith("docker://"):
                    continue
                with self.subTest(path=path.name, reference=reference):
                    self.assertRegex(reference, r"^[^@]+@[0-9a-f]{40}$")

    def test_permissions_are_least_privilege(self) -> None:
        for name in REUSABLE_WORKFLOWS - {"container-release.yml"}:
            with self.subTest(workflow=name):
                workflow = read(WORKFLOWS / name)
                self.assertRegex(workflow, r"permissions:\s+contents: read")
                self.assertNotIn("packages: read", workflow)
        self.assertRegex(
            read(WORKFLOWS / "container-release.yml"),
            r"permissions:\s+contents: read\s+packages: write\s+id-token: write",
        )

    def test_examples_are_thin_and_pin_the_v2_release(self) -> None:
        callers = list(EXAMPLES.rglob("*.yml"))
        self.assertGreaterEqual(len(callers), 2)
        for path in callers:
            workflow = read(path)
            meaningful = [
                line
                for line in workflow.splitlines()
                if line.strip() and not line.lstrip().startswith("#")
            ]
            with self.subTest(path=path.relative_to(ROOT)):
                self.assertLessEqual(len(meaningful), 45)
                self.assertIn("tesserix/tesserix-workflows/", workflow)
                self.assertIn("@v2.2.0", workflow)
                self.assertNotIn("@main", workflow)

    def test_architecture_decision_records_migration_and_rollback(self) -> None:
        decision = read(ROOT / "docs" / "adr" / "0001-reusable-workflow-boundaries.md")
        for guarantee in (
            "20 product repositories",
            "p95",
            "five minutes",
            "Failure behaviour",
            "Migration",
            "Rollback",
            "v2.0.0",
            "Expo mobile quality",
            "exact local IPA",
        ):
            with self.subTest(guarantee=guarantee):
                self.assertIn(guarantee, decision)


if __name__ == "__main__":
    unittest.main()
