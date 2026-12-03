#Requires -RunAsAdministrator
# Lets Stadia controllers reach Stadiacast through Windows Firewall.
#
# Add the rules:     .\setup-firewall.ps1 -Network 192.168.50.0/24
# Remove the rules:  .\setup-firewall.ps1 -Remove

[CmdletBinding(DefaultParameterSetName = 'Add')]
param(
    # The network your controllers are on, such as 192.168.50.0/24. Nothing else is allowed in.
    [Parameter(Mandatory, ParameterSetName = 'Add')]
    [ValidatePattern('^(\d{1,3}\.){3}\d{1,3}/([89]|[12]\d|3[0-2])$')]
    [string]$Network,

    # How many controllers you want to use at once.
    [Parameter(ParameterSetName = 'Add')]
    [ValidateRange(1, 8)]
    [int]$Controllers = 4,

    # Remove the rules instead of adding them.
    [Parameter(Mandatory, ParameterSetName = 'Remove')]
    [switch]$Remove
)
$ErrorActionPreference = 'Stop'

# All rules carry this group name, so this script only ever touches its own rules.
$group = 'Stadiacast Tray'

# Step 1: Delete rules from an earlier run, so running this again doesn't create duplicates.
Get-NetFirewallRule -Group $group -ErrorAction SilentlyContinue | Remove-NetFirewallRule
if ($Remove) { Write-Host 'Stadiacast Tray firewall rules removed.'; return }

# Step 2: Work out the controller ports. Each controller needs two, starting at 40000.
$lastPort = 40000 + 2 * $Controllers - 1

# Step 3: These settings apply to every rule: incoming traffic, from the controllers' network only.
$common = @{ Group = $group; Direction = 'Inbound'; Action = 'Allow'; RemoteAddress = $Network }

# Step 4: DNS (UDP 53), so controllers can find Stadiacast.
New-NetFirewallRule @common -DisplayName 'Stadiacast DNS' -Protocol UDP -LocalPort 53 | Out-Null

# Step 5: Time (UDP 123), so controllers can set their clock.
New-NetFirewallRule @common -DisplayName 'Stadiacast time' -Protocol UDP -LocalPort 123 | Out-Null

# Step 6: HTTPS (TCP 443), so controllers can sign in to Stadiacast.
New-NetFirewallRule @common -DisplayName 'Stadiacast HTTPS' -Protocol TCP -LocalPort 443 | Out-Null

# Step 7: Controller data (UDP 40000 and up): button presses, rumble and audio.
New-NetFirewallRule @common -DisplayName 'Stadiacast controllers' -Protocol UDP -LocalPort "40000-$lastPort" | Out-Null

# Step 8: Show what was added.
Write-Host "Done. Allowed from ${Network}: UDP 53, 123, 40000-$lastPort and TCP 443 ($Controllers controllers)."
