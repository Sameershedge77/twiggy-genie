$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
function Invoke-Checked {
  param([string]$Program, [string[]]$Arguments)
  & $Program @Arguments
  if ($LASTEXITCODE -ne 0) { throw "Failed running $Program $Arguments" }
}
if (!(Get-Command git -ErrorAction SilentlyContinue) -or !(Get-Command gh -ErrorAction SilentlyContinue)) {
  throw "Install Git and GitHub CLI, then reopen PowerShell."
}
gh auth status
if ($LASTEXITCODE -ne 0) { Invoke-Checked gh @('auth','login','--web','--git-protocol','https','--hostname','github.com') }
Invoke-Checked gh @('auth','setup-git')
if (!(Test-Path .git)) { Invoke-Checked git @('init','-b','main') }
$user = gh api user --jq .login
if (!$user) { throw "Sign in to GitHub first" }
if (!(git config user.name)) { git config --local user.name $user }
if (!(git config user.email)) { git config --local user.email "$user@users.noreply.github.com" }
Invoke-Checked git @('add','--','*.py','*.md','requirements.txt','Dockerfile','data','static','.gitignore','.dockerignore','render.yaml','publish.ps1','results.json','preview.png')
git diff --cached --quiet
if ($LASTEXITCODE -ne 0) { Invoke-Checked git @('commit','-m','Build Twiggy Genie commerce, MCP and ordering agent') }
if (git remote) { throw "A remote already exists. Check git remote -v before publishing." }
Invoke-Checked gh @('repo','create','twiggy-genie','--public','--source=.','--remote=origin','--push')
Write-Host "GitHub: https://github.com/$user/twiggy-genie"
Start-Process "https://render.com/deploy?repo=https://github.com/$user/twiggy-genie"
