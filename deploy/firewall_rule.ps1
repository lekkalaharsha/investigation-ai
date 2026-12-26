# Blocks outbound traffic of the installed programs in Windows Firewall (FR-14.2). STUB for the installer (M9.5).
# Needs administrator rights, but the app installs per user without them, so this is an extra step for IT staff.
# It does NOT cover msedgewebview2.exe: that program is shared with other apps, so blocking it would break them.
# The app is built to stay offline without this rule. Preview: firewall_rule.ps1 -InstallDir <folder> -WhatIf
[CmdletBinding(SupportsShouldProcess)]
param([Parameter(Mandatory)][string]$InstallDir)
$ErrorActionPreference = "Stop"
$programs = Get-ChildItem -Path $InstallDir -Recurse -File -Include InvestigationAI.exe, postgres.exe, llama-server.exe
if (-not $programs) { throw "No InvestigationAI programs found in $InstallDir" }
foreach ($p in $programs) {
  if ($PSCmdlet.ShouldProcess($p.FullName, "Block outbound traffic")) {
    New-NetFirewallRule -DisplayName "InvestigationAI: block outbound ($($p.Name))" -Group "InvestigationAI" `
      -Direction Outbound -Action Block -Program $p.FullName -Profile Any | Out-Null
  }
}
