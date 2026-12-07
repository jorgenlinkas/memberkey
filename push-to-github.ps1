# Push the local MemberKey HA / HACS scaffold to github.com/jorgenlinkas/memberkey
#
# Prerequisites:
#   - Git for Windows
#   - Write access to https://github.com/jorgenlinkas/memberkey
#   - Auth via one of:
#       gh auth login
#       Git Credential Manager (usual with Git for Windows)
#       Personal Access Token when Git prompts for password
#
# Usage (PowerShell):
#   cd path\to\memberkey-homeassistant
#   .\push-to-github.ps1
#
# Optional:
#   .\push-to-github.ps1 -RemoteUrl "https://github.com/jorgenlinkas/memberkey.git" -Branch main

[CmdletBinding()]
param(
    [string]$RemoteName = "origin",
    [string]$RemoteUrl = "https://github.com/jorgenlinkas/memberkey.git",
    [string]$Branch = "main"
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
        throw "Missing required command: $Name. Install Git for Windows (and optionally GitHub CLI)."
    }
}

Assert-Command git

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

$existing = $null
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

if (Get-Command gh -ErrorAction SilentlyContinue) {
    gh auth status *> $null
    if ($LASTEXITCODE -eq 0) {
        Write-Host "==> Using GitHub CLI credentials (gh auth setup-git)"
        gh auth setup-git
    }
}

$head = (git rev-parse --short HEAD).Trim()
$subject = (git log -1 --pretty=%s).Trim()
Write-Host "==> HEAD: $head — $subject"
Write-Host "==> Pushing $Branch -> $RemoteName ..."
git push -u $RemoteName $Branch
if ($LASTEXITCODE -ne 0) {
    throw @"
git push failed.

If Git asked for a password, use a GitHub Personal Access Token (classic: repo scope)
or run:  gh auth login
Then re-run this script.
"@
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
Write-Host "HACS:       Custom repositories -> https://github.com/jorgenlinkas/memberkey -> Integration -> MemberKey"
