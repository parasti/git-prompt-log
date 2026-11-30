#!/usr/bin/env bash
set -euo pipefail

# git-prompt-log installer
# Installs the CLI binary and optional assistant skill.

PREFIX="${PREFIX:-$HOME/.local}"
BIN_DIR="${PREFIX}/bin"
SKILL_DIR="${HOME}/.gemini/config/skills/git-prompt-log"

GLOBAL_SKILL=""

usage() {
    cat << 'HELP'
Usage: ./install.sh [options]

Options:
  --prefix <dir>       Installation prefix (default: ~/.local)
  --skill              Install assistant skill globally without asking (~/.gemini/config/skills)
  --no-skill           Skip assistant skill installation
  -y, --yes            Assume yes to all prompts
  -h, --help           Show this help message
HELP
    exit 0
}

while [[ $# -gt 0 ]]; do
    case "$1" in
        --prefix)
            PREFIX="$2"
            BIN_DIR="${PREFIX}/bin"
            shift 2
            ;;
        --skill|--global)
            GLOBAL_SKILL=true
            shift
            ;;
        --no-skill|--local-only)
            GLOBAL_SKILL=false
            shift
            ;;
        -y|--yes)
            GLOBAL_SKILL=true
            shift
            ;;
        -h|--help)
            usage
            ;;
        *)
            echo "Unknown option: $1" >&2
            exit 1
            ;;
    esac
done

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SOURCE_BIN="${SCRIPT_DIR}/bin/git-prompt-log"
SOURCE_SKILL="${SCRIPT_DIR}/SKILL.md"

if [[ ! -f "${SOURCE_BIN}" ]]; then
    echo "Error: Cannot find ${SOURCE_BIN}" >&2
    exit 1
fi

echo "==> Installing git-prompt-log CLI..."

# 1. Install CLI binary (preprocessing in embedded GitHub Check templates)
mkdir -p "${BIN_DIR}"
TMP_BIN="$(mktemp)"
trap 'rm -f "${TMP_BIN}"' EXIT
python3 - "${SCRIPT_DIR}" "${SOURCE_BIN}" "${TMP_BIN}" <<'PY'
import sys
from pathlib import Path

repo_dir, src_bin, out_bin = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
content = src_bin.read_text(encoding="utf-8")
wf_path = repo_dir / ".github" / "workflows" / "prompt-log-check.yml"
script_path = repo_dir / ".github" / "scripts" / "prompt_log_check.py"

if wf_path.exists() and script_path.exists():
    wf_literal = repr(wf_path.read_text(encoding="utf-8"))
    script_literal = repr(script_path.read_text(encoding="utf-8"))
    content = content.replace(
        "_EMBEDDED_GITHUB_CHECK_WORKFLOW: Optional[str] = None",
        f"_EMBEDDED_GITHUB_CHECK_WORKFLOW: Optional[str] = {wf_literal}",
        1,
    )
    content = content.replace(
        "_EMBEDDED_GITHUB_CHECK_SCRIPT: Optional[str] = None",
        f"_EMBEDDED_GITHUB_CHECK_SCRIPT: Optional[str] = {script_literal}",
        1,
    )

out_bin.write_text(content, encoding="utf-8")
PY
install -m 755 "${TMP_BIN}" "${BIN_DIR}/git-prompt-log"
echo "  [+] Installed executable: ${BIN_DIR}/git-prompt-log"

# Helper for interactive prompt
prompt_yes_no() {
    local prompt_msg="$1"
    local default_ans="$2" # 'y' or 'n'

    # Non-interactive environment fallback to default
    if [[ ! -t 0 ]]; then
        [[ "$default_ans" == "y" ]] && return 0 || return 1
    fi

    local ans
    read -r -p "${prompt_msg} " ans || true
    ans="$(echo "${ans}" | tr '[:upper:]' '[:lower:]')"
    if [[ -z "${ans}" ]]; then
        ans="${default_ans}"
    fi
    [[ "${ans}" == "y" || "${ans}" == "yes" ]]
}

echo ""
echo "Configuration:"

# 2. Global Antigravity skill
if [[ -z "${GLOBAL_SKILL}" ]]; then
    if prompt_yes_no "Install Antigravity assistant skill globally (~/.gemini/config/skills)? [y/N]" "n"; then
        GLOBAL_SKILL=true
    else
        GLOBAL_SKILL=false
    fi
fi

if [[ "${GLOBAL_SKILL}" = true && -f "${SOURCE_SKILL}" ]]; then
    mkdir -p "${SKILL_DIR}"
    cp "${SOURCE_SKILL}" "${SKILL_DIR}/SKILL.md"
    echo "  [+] Installed global skill: ${SKILL_DIR}/SKILL.md"
else
    echo "  [-] Skipped global skill installation"
fi

# 3. Check PATH
case ":$PATH:" in
    *":${BIN_DIR}:"*)
        ;;
    *)
        echo ""
        echo "Notice: ${BIN_DIR} is not currently in your PATH."
        echo "Add it to your shell configuration (e.g. ~/.zshrc or ~/.bashrc):"
        echo "  export PATH=\"${BIN_DIR}:\$PATH\""
        ;;
esac

echo ""
echo "==> Installation complete!"
echo ""
echo "To enable git-prompt-log in a repository, run:"
echo "  cd /path/to/my-repo"
echo "  git prompt-log init"
