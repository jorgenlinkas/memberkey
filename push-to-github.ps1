# Push MemberKey HA / HACS scaffold to github.com/jorgenlinkas/memberkey
#
# Auth: opens a browser / shows a URL (GitHub device login). No PAT paste needed.
#
# Usage:
#   cd path\to\memberkey-homeassistant
#   .\push-to-github.ps1
#
# First time GitHub CLI may print a code + URL like https://github.com/login/device
# — open it, paste the code, approve access, then the script continues and pushes.

[CmdletBinding()]
param(
    [string]$RemoteName = "origin",
    [string]$RemoteUrl = "https://github.com/jorgenlinkas/memberkey.git",
    [string]$Branch = "main",
    [switch]$SkipLogin
)

$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Root

Write-Host "==> Repo:     $Root"
Write-Host "==> Remote:   $RemoteName -> $RemoteUrl"
Write-Host "==> Branch:   $Branch"
Write-Host ""

function Assert-Command([string]$Name) {
    if (-not (Get-Command $Name -ErrorAction SilentlyContinue)) {
        throw "Missing required command: $Name"
    }
}

Assert-Command git

if (-not (Get-Command gh -ErrorAction SilentlyContinue)) {
    Write-Host @"

GitHub CLI (gh) is required for one-click URL login.

Install (pick one):
  winget install --id GitHub.cli
  # or: https://cli.github.com/

Then re-run:  .\push-to-github.ps1

"@ -ForegroundColor Yellow
    throw "Install GitHub CLI (gh), then run this script again."
}

# --- URL / browser authentication ---
if (-not $SkipLogin) {
    gh auth status -h github.com *> $null
    if ($LASTEXITCODE -ne 0) {
        Write-Host ""
        Write-Host "Not logged in to GitHub." -ForegroundColor Cyan
        Write-Host "A browser window or a URL + one-time code will appear." -ForegroundColor Cyan
        Write-Host "Open the URL, enter the code, approve access, then return here." -ForegroundColor Cyan
        Write-Host ""
        # --web uses browser when possible; falls back to device code + URL
        gh auth login --hostname github.com --git-protocol https --web --scopes "repo"
        if ($LASTEXITCODE -ne 0) {
            throw "GitHub login failed or was cancelled."
        }
    } else {
        Write-Host "==> Already logged in to GitHub (gh)"
        gh auth status -h github.com
    }
    Write-Host "==> Configuring git to use gh credentials"
    gh auth setup-git
}

git rev-parse --is-inside-work-tree *> $null
if ($LASTEXITCODE -ne 0) {
    throw "Not a git repository: $Root"
}

$status = git status --porcelain
if ($status) {
    Write-Host "Working tree is dirty:" -ForegroundColor Red
    git status --short
    throw "Commit or stash changes before pushing."
}

$current = (git branch --show-current).Trim()
if ($current -ne $Branch) {
    Write-Host "==> Checking out $Branch (was on $current)"
    git checkout $Branch
    if ($LASTEXITCODE -ne 0) { throw "git checkout failed" }
}

git remote get-url $RemoteName *> $null
if ($LASTEXITCODE -eq 0) {
    $existing = (git remote get-url $RemoteName).Trim()
    if ($existing -ne $RemoteUrl) {
        Write-Host "==> Updating remote $RemoteName"
        Write-Host "    was: $existing"
        Write-Host "    now: $RemoteUrl"
        git remote set-url $RemoteName $RemoteUrl
        if ($LASTEXITCODE -ne 0) { throw "git remote set-url failed" }
    } else {
        Write-Host "==> Remote $RemoteName already points at $RemoteUrl"
    }
} else {
    Write-Host "==> Adding remote $RemoteName"
    git remote add $RemoteName $RemoteUrl
    if ($LASTEXITCODE -ne 0) { throw "git remote add failed" }
}

$head = (git rev-parse --short HEAD).Trim()
$subject = (git log -1 --pretty=%s).Trim()
Write-Host "==> HEAD: $head — $subject"
Write-Host "==> Pushing $Branch -> $RemoteName ..."
git push -u $RemoteName $Branch
if ($LASTEXITCODE -ne 0) {
    throw "git push failed. Make sure the logged-in GitHub user can write to jorgenlinkas/memberkey."
}

Write-Host ""
Write-Host "==> Verifying custom_components/memberkey on remote"
git fetch $RemoteName $Branch
$files = git ls-tree -r --name-only "$RemoteName/$Branch" | Select-String -Pattern '^custom_components/memberkey/'
if (-not $files) {
    throw "Push completed but custom_components/memberkey/ was not found on $RemoteName/$Branch"
}
$files | Select-Object -First 20 | ForEach-Object { Write-Host $_ }

Write-Host ""
Write-Host "Done."
Write-Host "Clone URL:  $RemoteUrl"
Write-Host "HACS:       https://github.com/jorgenlinkas/memberkey  (Custom repositories -> Integration)"
