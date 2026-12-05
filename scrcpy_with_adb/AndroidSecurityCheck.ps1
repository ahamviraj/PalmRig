<#
 Android Security Check - heuristic compromise scanner for a USB-connected Android device.
 Requirements: Windows 11 (built-in PowerShell + .NET) and adb.exe from Google platform-tools.
 Read-only: this tool never changes, installs or removes anything on the phone.
#>

Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
[System.Windows.Forms.Application]::EnableVisualStyles()

$script:Adb      = $null
$script:Serial   = $null
$script:Findings = @()
$script:Colors   = @{
    OK   = [System.Drawing.Color]::FromArgb(0, 140, 60)
    INFO = [System.Drawing.Color]::FromArgb(90, 90, 90)
    WARN = [System.Drawing.Color]::FromArgb(205, 120, 0)
    HIGH = [System.Drawing.Color]::FromArgb(200, 0, 0)
    HEAD = [System.Drawing.Color]::FromArgb(0, 70, 160)
}

# ---------------------------------------------------------------- adb helpers
function Find-Adb {
    $c = @()
    if ($PSScriptRoot) {
        $c += (Join-Path $PSScriptRoot 'adb.exe')
        $c += (Join-Path $PSScriptRoot 'platform-tools\adb.exe')
    }
    $cmd = Get-Command adb.exe -ErrorAction SilentlyContinue
    if ($cmd) { $c += $cmd.Source }
    $c += "$env:LOCALAPPDATA\Android\Sdk\platform-tools\adb.exe"
    $c += "$env:USERPROFILE\Downloads\platform-tools\adb.exe"
    $c += "$env:USERPROFILE\platform-tools\adb.exe"
    $c += 'C:\platform-tools\adb.exe'
    foreach ($p in $c) { if ($p -and (Test-Path $p)) { return $p } }
    return $null
}

function Get-Devices {
    if (-not $script:Adb) { return @() }
    $out = & $script:Adb devices 2>&1 | Out-String
    $list = @()
    foreach ($line in ($out -split "`n")) {
        if ($line -match '^(\S+)\s+(device|unauthorized|offline)\s*$') {
            $list += ('{0}  ({1})' -f $Matches[1], $Matches[2])
        }
    }
    return $list
}

function Sh([string]$cmd) {
    $out = & $script:Adb -s $script:Serial shell $cmd 2>&1 | Out-String
    return $out.Trim()
}
function Prop([string]$name) { return (Sh "getprop $name") }
function Setting([string]$ns, [string]$key) {
    $v = Sh "settings get $ns $key"
    if ($v -eq 'null' -or $v -match 'Exception|not found|Error') { return '' }
    return $v
}

# ---------------------------------------------------------------- GUI
$form = New-Object System.Windows.Forms.Form
$form.Text = 'Android Security Check'
$form.Size = New-Object System.Drawing.Size(900, 720)
$form.StartPosition = 'CenterScreen'
$form.Font = New-Object System.Drawing.Font('Segoe UI', 9)

$lblAdb = New-Object System.Windows.Forms.Label
$lblAdb.Text = 'adb.exe:'; $lblAdb.Location = '12,16'; $lblAdb.AutoSize = $true
$txtAdb = New-Object System.Windows.Forms.TextBox
$txtAdb.Location = '75,12'; $txtAdb.Width = 650; $txtAdb.Anchor = 'Top,Left,Right'
$btnBrowse = New-Object System.Windows.Forms.Button
$btnBrowse.Text = 'Browse...'; $btnBrowse.Location = '735,10'; $btnBrowse.Width = 130; $btnBrowse.Anchor = 'Top,Right'

$lblDev = New-Object System.Windows.Forms.Label
$lblDev.Text = 'Device:'; $lblDev.Location = '12,50'; $lblDev.AutoSize = $true
$cmbDev = New-Object System.Windows.Forms.ComboBox
$cmbDev.Location = '75,46'; $cmbDev.Width = 420; $cmbDev.DropDownStyle = 'DropDownList'
$btnRefresh = New-Object System.Windows.Forms.Button
$btnRefresh.Text = 'Refresh'; $btnRefresh.Location = '505,44'; $btnRefresh.Width = 90
$btnScan = New-Object System.Windows.Forms.Button
$btnScan.Text = 'Scan device'; $btnScan.Location = '605,44'; $btnScan.Width = 120
$btnScan.BackColor = [System.Drawing.Color]::FromArgb(0, 100, 200); $btnScan.ForeColor = 'White'
$btnScan.FlatStyle = 'Flat'
$btnSave = New-Object System.Windows.Forms.Button
$btnSave.Text = 'Save report...'; $btnSave.Location = '735,44'; $btnSave.Width = 130; $btnSave.Anchor = 'Top,Right'

$lblVerdict = New-Object System.Windows.Forms.Label
$lblVerdict.Location = '12,82'; $lblVerdict.Size = New-Object System.Drawing.Size(860, 28)
$lblVerdict.Font = New-Object System.Drawing.Font('Segoe UI', 11, [System.Drawing.FontStyle]::Bold)
$lblVerdict.Text = 'Connect your phone (USB debugging on), pick it above and press "Scan device".'
$lblVerdict.Anchor = 'Top,Left,Right'

$rtb = New-Object System.Windows.Forms.RichTextBox
$rtb.Location = '12,115'; $rtb.Size = New-Object System.Drawing.Size(860, 555)
$rtb.Anchor = 'Top,Bottom,Left,Right'
$rtb.ReadOnly = $true; $rtb.BackColor = 'White'
$rtb.Font = New-Object System.Drawing.Font('Consolas', 9.5)

$form.Controls.AddRange(@($lblAdb, $txtAdb, $btnBrowse, $lblDev, $cmbDev, $btnRefresh, $btnScan, $btnSave, $lblVerdict, $rtb))

function Log([string]$text, $color) {
    $rtb.SelectionStart = $rtb.TextLength
    $rtb.SelectionLength = 0
    $rtb.SelectionColor = $color
    $rtb.AppendText($text + "`r`n")
    $rtb.SelectionColor = $rtb.ForeColor
    $rtb.ScrollToCaret()
    [System.Windows.Forms.Application]::DoEvents()
}

function Add-Finding([string]$Level, [string]$Title, [string]$Detail) {
    $script:Findings += [pscustomobject]@{ Level = $Level; Title = $Title; Detail = $Detail }
    $tags = @{ OK = '[ OK ]'; INFO = '[INFO]'; WARN = '[WARN]'; HIGH = '[HIGH]' }
    Log ('{0} {1}' -f $tags[$Level], $Title) $script:Colors[$Level]
    if ($Detail) {
        foreach ($l in ($Detail -split "`n")) {
            if ($l.Trim()) { Log ('        ' + $l.TrimEnd()) $script:Colors[$Level] }
        }
    }
}
function Section([string]$name) {
    Log '' $script:Colors.HEAD
    Log ('=== ' + $name + ' ===') $script:Colors.HEAD
}

function Refresh-Devices {
    $cmbDev.Items.Clear()
    $txtAdb.Text = if ($script:Adb) { $script:Adb } else { '' }
    $devs = Get-Devices
    foreach ($d in $devs) { [void]$cmbDev.Items.Add($d) }
    if ($cmbDev.Items.Count -gt 0) { $cmbDev.SelectedIndex = 0 }
}

# ---------------------------------------------------------------- knowledge lists
$StalkerRegex  = 'mspy|flexispy|spyera|hoverwatch|cocospy|thetruthspy|truthspy|eyezy|spyic|xnspy|webwatcher|clevguard|umobix|spyzie|tispy|mobistealth|ikeymonitor|spyfone|highster|retinax|retina-x|spybubble|spyhuman|mobilespy|cerberus|keylog|stealth|stalk|snoop|spy|hidden\.?(app|cam|rec)|callrecord|sms.?forward|phone.?track|gps.?track|monitorapp|monitoring'
$RemoteRegex   = 'anydesk|teamviewer|rustdesk|airdroid|vnc|remotecontrol|remote\.control|splashtop|mobizen|ammyy|dwservice|chrome\.remote|droidjack|androrat|spynote|cerberusrat|rat\.client|metasploit|meterpreter|payload'
$RootPkgRegex  = 'topjohnwu\.magisk|chainfire\.supersu|koushikdutta\.superuser|noshufou\.android\.su|kingroot|kingouser|me\.weishu\.kernelsu|com\.zhuoyi\.system\.root|stericson\.busybox|rootcloak|lsposed|xposed|frida'
$TrustedInstallers = '^(com\.android\.vending|com\.sec\.android\.app\.samsungapps|com\.amazon\.venezia|com\.huawei\.appmarket|com\.xiaomi\.mipicks|com\.heytap\.market|com\.oppo\.market|com\.bbk\.appstore|com\.vivo\.appstore|org\.fdroid\.fdroid|com\.google\.android\.apps\.nbu\.files)$'
$SideloadInstallers = '^(null|com\.google\.android\.packageinstaller|com\.android\.packageinstaller)$'
$SafeAccessibility = 'talkback|marvin|accessibility\.(switchaccess|selecttospeak|voiceaccess)|voiceaccess|samsung|bixby|com\.google\.android\.gms|lastpass|bitwarden|1password'
$BadProcRegex  = 'frida|magiskd|metasploit|meterpreter|ncat|netcat|\bnc\b|tcpdump|drozer|busybox|reverse|msfvenom|androrat|droidjack'
$SuspPorts     = @(4444, 4445, 1337, 31337, 6666, 6667, 9001, 8888, 12345)

# ---------------------------------------------------------------- the scan
function Run-Scan {
    $rtb.Clear()
    $script:Findings = @()
    $lblVerdict.ForeColor = $script:Colors.INFO
    $lblVerdict.Text = 'Scanning...'

    if (-not $script:Adb -or -not (Test-Path $script:Adb)) {
        $lblVerdict.Text = 'adb.exe not found. Use "Browse..." to select it from your platform-tools folder.'
        return
    }
    if ($cmbDev.SelectedItem -eq $null) {
        $lblVerdict.Text = 'No device selected. Connect a phone, allow USB debugging, press Refresh.'
        return
    }
    $sel = [string]$cmbDev.SelectedItem
    $script:Serial = ($sel -split '\s+')[0]
    if ($sel -match 'unauthorized') {
        $lblVerdict.Text = 'Device is unauthorized: unlock the phone and accept the "Allow USB debugging" prompt, then Refresh.'
        return
    }
    if ($sel -match 'offline') {
        $lblVerdict.Text = 'Device is offline: re-plug the cable and Refresh.'
        return
    }
    $btnScan.Enabled = $false
    $form.Cursor = 'WaitCursor'

    try {
        # ---------- device info
        Section 'Device information'
        $model   = Prop 'ro.product.model'
        $brand   = Prop 'ro.product.manufacturer'
        $release = Prop 'ro.build.version.release'
        $sdk     = Prop 'ro.build.version.sdk'
        $patch   = Prop 'ro.build.version.security_patch'
        Add-Finding 'INFO' ("$brand $model - Android $release (API $sdk)") ("Security patch: $patch`nSerial: $($script:Serial)")

        # ---------- OS integrity
        Section 'System integrity'
        $sdkNum = 0; [void][int]::TryParse($sdk, [ref]$sdkNum)
        if ($sdkNum -gt 0 -and $sdkNum -le 30) {
            Add-Finding 'WARN' 'Old Android version' "Android $release no longer gets security updates; known exploits may work against it."
        } else { Add-Finding 'OK' 'Android version is still within a supported range' '' }

        try {
            $pd = [datetime]::ParseExact($patch, 'yyyy-MM-dd', $null)
            $months = ((Get-Date) - $pd).TotalDays / 30.4
            if ($months -gt 18) { Add-Finding 'WARN' ('Security patch is {0:N0} months old' -f $months) 'Install pending system updates.' }
            elseif ($months -gt 9) { Add-Finding 'INFO' ('Security patch is {0:N0} months old' -f $months) '' }
            else { Add-Finding 'OK' 'Security patch is recent' $patch }
        } catch { Add-Finding 'INFO' 'Could not read security patch date' '' }

        $secure = Prop 'ro.secure'
        $debug  = Prop 'ro.debuggable'
        $tags   = Prop 'ro.build.tags'
        $type   = Prop 'ro.build.type'
        if ($secure -eq '0') { Add-Finding 'HIGH' 'ro.secure=0 (insecure build)' 'The system allows root shells over adb.' }
        if ($debug -eq '1')  { Add-Finding 'WARN' 'ro.debuggable=1' 'Debuggable system build (userdebug/eng or modified).' }
        if ($tags -match 'test-keys') { Add-Finding 'WARN' 'Build signed with test-keys' 'Custom/unofficial ROM or modified system image.' }
        if ($type -match 'eng|userdebug') { Add-Finding 'WARN' "Build type is '$type'" '' }
        if ($secure -ne '0' -and $debug -ne '1' -and $tags -notmatch 'test-keys' -and $type -notmatch 'eng|userdebug') {
            Add-Finding 'OK' 'Official-style secure build (release-keys, not debuggable)' ''
        }

        $vb = Prop 'ro.boot.verifiedbootstate'
        $fl = Prop 'ro.boot.flash.locked'
        if ($vb -eq 'orange' -or $fl -eq '0') { Add-Finding 'WARN' 'Bootloader is unlocked' 'An unlocked bootloader lets someone with physical access modify the OS. Verified boot is disabled.' }
        elseif ($vb -eq 'yellow') { Add-Finding 'WARN' 'Verified boot state: yellow' 'Custom OS key in use.' }
        elseif ($vb -eq 'green' -or $fl -eq '1') { Add-Finding 'OK' 'Bootloader locked / verified boot green' '' }
        else { Add-Finding 'INFO' 'Verified boot state unavailable' '' }

        $se = Sh 'getenforce'
        if ($se -match 'Permissive') { Add-Finding 'HIGH' 'SELinux is Permissive' 'Normally Enforcing; permissive removes a major protection layer.' }
        elseif ($se -match 'Enforcing') { Add-Finding 'OK' 'SELinux is Enforcing' '' }
        else { Add-Finding 'INFO' 'SELinux state unknown' $se }

        # ---------- root
        Section 'Root indicators'
        $suFiles = Sh 'for p in /system/bin/su /system/xbin/su /sbin/su /su/bin/su /system/sbin/su /vendor/bin/su /data/local/su /data/local/bin/su /data/local/xbin/su /system/app/Superuser.apk /system/app/SuperSU.apk; do [ -e $p ] && echo $p; done'
        $whichSu = Sh 'which su'
        $myId = Sh 'id'
        $rootFound = $false
        if ($suFiles) { Add-Finding 'HIGH' 'su binary / superuser app files found' $suFiles; $rootFound = $true }
        elseif ($whichSu -and $whichSu -notmatch 'not found|no su') { Add-Finding 'HIGH' 'su is available in PATH' $whichSu; $rootFound = $true }
        if ($myId -match 'uid=0') { Add-Finding 'HIGH' 'adb shell is running as root' $myId; $rootFound = $true }
        if (-not $rootFound) { Add-Finding 'OK' 'No obvious root binaries found' '' }

        # ---------- packages
        Section 'Installed apps'
        $allPk = (Sh 'pm list packages') -split "`n" | ForEach-Object { ($_ -replace '^package:', '').Trim() } | Where-Object { $_ }
        $rootPk = $allPk | Where-Object { $_ -match $RootPkgRegex }
        if ($rootPk) { Add-Finding 'HIGH' 'Root / hooking framework apps installed' ($rootPk -join "`n") }
        else { Add-Finding 'OK' 'No root or hooking framework packages (Magisk, SuperSU, Xposed, Frida...)' '' }

        $tp = (Sh 'pm list packages -3 -i') -split "`n"
        $thirdParty = @()
        foreach ($line in $tp) {
            if ($line -match 'package:(\S+)\s+installer=(\S+)') {
                $thirdParty += [pscustomobject]@{ Pkg = $Matches[1]; Installer = $Matches[2] }
            } elseif ($line -match 'package:(\S+)') {
                $thirdParty += [pscustomobject]@{ Pkg = $Matches[1]; Installer = 'null' }
            }
        }
        Add-Finding 'INFO' ("{0} user-installed apps, {1} total packages" -f $thirdParty.Count, $allPk.Count) ''

        $stalker = $thirdParty | Where-Object { $_.Pkg -match $StalkerRegex }
        if ($stalker) { Add-Finding 'HIGH' 'Apps with spyware / stalkerware-like names' (($stalker | ForEach-Object { '{0}  (installer: {1})' -f $_.Pkg, $_.Installer }) -join "`n") }
        else { Add-Finding 'OK' 'No user-installed apps matching known spyware names' '' }

        $remote = $allPk | Where-Object { $_ -match $RemoteRegex }
        if ($remote) { Add-Finding 'WARN' 'Remote-control / RAT-style apps present' (($remote -join "`n") + "`nIgnore if you installed these yourself.") }

        $side = $thirdParty | Where-Object { $_.Installer -match $SideloadInstallers }
        $unknownStore = $thirdParty | Where-Object { $_.Installer -notmatch $SideloadInstallers -and $_.Installer -notmatch $TrustedInstallers }
        if ($side) { Add-Finding 'WARN' ("{0} sideloaded app(s) (not from an app store)" -f @($side).Count) (($side | ForEach-Object { $_.Pkg }) -join "`n") }
        else { Add-Finding 'OK' 'All user apps came from known app stores' '' }
        if ($unknownStore) { Add-Finding 'INFO' 'Apps from other installers' (($unknownStore | ForEach-Object { '{0}  (via {1})' -f $_.Pkg, $_.Installer }) -join "`n") }

        # sensitive permissions on sideloaded / suspicious apps
        $check = @($side) + @($stalker) | Where-Object { $_ } | Select-Object -ExpandProperty Pkg -Unique | Select-Object -First 20
        if ($check) {
            $permRegex = 'android\.permission\.(RECORD_AUDIO|CAMERA|READ_SMS|RECEIVE_SMS|SEND_SMS|READ_CALL_LOG|PROCESS_OUTGOING_CALLS|ACCESS_FINE_LOCATION|ACCESS_BACKGROUND_LOCATION|READ_CONTACTS|READ_PHONE_STATE)(?=: granted=true)'
            $lines = @()
            foreach ($p in $check) {
                $d = Sh "dumpsys package $p"
                $granted = [regex]::Matches($d, $permRegex) | ForEach-Object { $_.Groups[1].Value } | Select-Object -Unique
                if ($granted) { $lines += ('{0}: {1}' -f $p, ($granted -join ', ')) }
            }
            if ($lines) { Add-Finding 'WARN' 'Sideloaded/suspicious apps holding sensitive permissions' ($lines -join "`n") }
        }

        # ---------- abuse of privileged features
        Section 'Privileged features commonly abused by spyware'
        $acc = Setting 'secure' 'enabled_accessibility_services'
        if ($acc) {
            $items = $acc -split ':' | Where-Object { $_ }
            $odd = $items | Where-Object { $_ -notmatch $SafeAccessibility }
            if ($odd) { Add-Finding 'WARN' 'Accessibility services enabled (can read screen / log keystrokes)' ((($odd) -join "`n") + "`nVerify you recognise each one.") }
            else { Add-Finding 'OK' 'Only well-known accessibility services enabled' ($items -join "`n") }
        } else { Add-Finding 'OK' 'No accessibility services enabled' '' }

        $nl = Setting 'secure' 'enabled_notification_listeners'
        if ($nl) {
            $nitems = $nl -split ':' | Where-Object { $_ }
            Add-Finding 'WARN' 'Apps can read all your notifications (incl. OTP codes)' ((($nitems) -join "`n") + "`nVerify you recognise each one.")
        } else { Add-Finding 'OK' 'No third-party notification listeners' '' }

        $dp = Sh 'dumpsys device_policy'
        $admins = [regex]::Matches($dp, 'ComponentInfo\{([^/}]+)/') | ForEach-Object { $_.Groups[1].Value } | Select-Object -Unique
        $admins = $admins | Where-Object { $_ -notmatch '^(com\.google\.android\.gms|android)$' }
        if ($admins) { Add-Finding 'WARN' 'Device administrator / policy apps' ((($admins) -join "`n") + "`nStalkerware often hides as a device admin so it cannot be uninstalled.") }
        else { Add-Finding 'OK' 'No unusual device administrators' '' }

        $overlay = (Sh 'cmd appops query-op SYSTEM_ALERT_WINDOW allow') -split "`n" | ForEach-Object { $_.Trim() } | Where-Object { $_ -match '^[a-zA-Z][\w]*(\.[\w]+)+$' }
        $overlay = $overlay | Where-Object { $thirdParty.Pkg -contains $_ }
        if ($overlay) { Add-Finding 'INFO' 'Third-party apps allowed to draw over other apps' (($overlay) -join "`n") }

        $inst = (Sh 'cmd appops query-op REQUEST_INSTALL_PACKAGES allow') -split "`n" | ForEach-Object { $_.Trim() } | Where-Object { $_ -match '^[a-zA-Z][\w]*(\.[\w]+)+$' }
        $inst = $inst | Where-Object { $thirdParty.Pkg -contains $_ }
        if ($inst) { Add-Finding 'INFO' 'Third-party apps allowed to install other apps' (($inst) -join "`n") }

        $pv = Setting 'global' 'package_verifier_enable'
        if ($pv -eq '0') { Add-Finding 'WARN' 'Play Protect app verification is disabled' '' }
        $va = Setting 'global' 'verifier_verify_adb_installs'
        if ($va -eq '0') { Add-Finding 'INFO' 'Verification of apps installed via adb is disabled' '' }

        # ---------- network
        Section 'Network & debugging'
        $tcpPort = Prop 'service.adb.tcp.port'
        if ($tcpPort -and $tcpPort -ne '-1' -and $tcpPort -ne '0') { Add-Finding 'WARN' "adb over network is enabled (port $tcpPort)" 'Anyone on the same network may reach the device if debugging is authorised.' }
        else { Add-Finding 'OK' 'adb over TCP/IP not enabled' '' }

        $proxy = Setting 'global' 'http_proxy'
        if ($proxy -and $proxy -ne ':0') { Add-Finding 'WARN' 'A global HTTP proxy is configured' "$proxy`nTraffic may be routed through someone else's server." }
        else { Add-Finding 'OK' 'No global proxy set' '' }

        $dnsMode = Setting 'global' 'private_dns_mode'
        $dnsHost = Setting 'global' 'private_dns_specifier'
        Add-Finding 'INFO' "Private DNS mode: $(if ($dnsMode) { $dnsMode } else { 'default' })" $dnsHost

        $ifs = (Sh 'ls /sys/class/net') -split '\s+' | Where-Object { $_ -match '^(tun|ppp|tap|wg|ipsec)\d*' }
        if ($ifs) { Add-Finding 'INFO' 'VPN / tunnel interface present' ((($ifs) -join ', ') + "`nNormal if you use a VPN; otherwise investigate.") }

        $tcp = Sh 'cat /proc/net/tcp /proc/net/tcp6'
        $bad = @(); $listen = @()
        foreach ($line in ($tcp -split "`n")) {
            if ($line -match '^\s*\d+:\s+([0-9A-Fa-f]+):([0-9A-Fa-f]{4})\s+([0-9A-Fa-f]+):([0-9A-Fa-f]{4})\s+([0-9A-Fa-f]{2})') {
                $lp = [Convert]::ToInt32($Matches[2], 16)
                $rp = [Convert]::ToInt32($Matches[4], 16)
                $st = $Matches[5]
                if ($st -eq '0A' -and $lp -gt 0) { $listen += $lp }
                if ($st -eq '01' -and ($SuspPorts -contains $rp)) { $bad += ("connected to remote port {0} (remote addr hex {1})" -f $rp, $Matches[3]) }
            }
        }
        if ($bad) { Add-Finding 'HIGH' 'Active connection to ports commonly used by reverse shells / RATs' (($bad | Select-Object -Unique) -join "`n") }
        else { Add-Finding 'OK' 'No active connections to well-known malicious ports' '' }
        $listen = $listen | Select-Object -Unique | Sort-Object
        if ($listen) { Add-Finding 'INFO' 'Local listening TCP ports' ($listen -join ', ') }

        $ps = (Sh 'ps -A') -split "`n" | Where-Object { $_ -match $BadProcRegex }
        if ($ps) { Add-Finding 'HIGH' 'Suspicious running processes' (($ps | Select-Object -First 10) -join "`n") }
        else { Add-Finding 'OK' 'No suspicious process names running' '' }
    }
    catch {
        Add-Finding 'WARN' 'Scan interrupted' $_.Exception.Message
    }

    # ---------- verdict
    $high = @($script:Findings | Where-Object Level -eq 'HIGH').Count
    $warn = @($script:Findings | Where-Object Level -eq 'WARN').Count
    Log '' $script:Colors.INFO
    if ($high -gt 0) {
        $lblVerdict.ForeColor = $script:Colors.HIGH
        $lblVerdict.Text = "RESULT: $high serious and $warn warning indicator(s) - device may be compromised or tampered with."
    } elseif ($warn -ge 3) {
        $lblVerdict.ForeColor = $script:Colors.WARN
        $lblVerdict.Text = "RESULT: $warn warning indicators - review them; likely risky settings or unwanted apps."
    } elseif ($warn -gt 0) {
        $lblVerdict.ForeColor = $script:Colors.WARN
        $lblVerdict.Text = "RESULT: $warn minor warning(s) - probably fine, but check them."
    } else {
        $lblVerdict.ForeColor = $script:Colors.OK
        $lblVerdict.Text = 'RESULT: No obvious signs of compromise found.'
    }
    Log 'NOTE: This is a heuristic check over adb. "No findings" does NOT prove a phone is clean - advanced spyware (e.g. Pegasus-class)' $script:Colors.INFO
    Log 'is designed to evade this. For high-risk cases use Amnesty''s MVT (Mobile Verification Toolkit) or a professional, and consider a factory reset.' $script:Colors.INFO

    $btnScan.Enabled = $true
    $form.Cursor = 'Default'
}

# ---------------------------------------------------------------- events
$btnBrowse.Add_Click({
    $dlg = New-Object System.Windows.Forms.OpenFileDialog
    $dlg.Filter = 'adb.exe|adb.exe'
    if ($dlg.ShowDialog() -eq 'OK') { $script:Adb = $dlg.FileName; Refresh-Devices }
})
$btnRefresh.Add_Click({
    if ($txtAdb.Text -and (Test-Path $txtAdb.Text)) { $script:Adb = $txtAdb.Text }
    [void](& $script:Adb start-server 2>&1)
    Refresh-Devices
})
$btnScan.Add_Click({ Run-Scan })
$btnSave.Add_Click({
    if (-not $script:Findings) { [void][System.Windows.Forms.MessageBox]::Show('Run a scan first.'); return }
    $dlg = New-Object System.Windows.Forms.SaveFileDialog
    $dlg.Filter = 'Text report|*.txt'
    $dlg.FileName = 'android-security-report-{0}.txt' -f (Get-Date -Format 'yyyyMMdd-HHmm')
    if ($dlg.ShowDialog() -eq 'OK') {
        $sb = New-Object System.Text.StringBuilder
        [void]$sb.AppendLine("Android Security Check report - $(Get-Date)")
        [void]$sb.AppendLine($lblVerdict.Text)
        [void]$sb.AppendLine('')
        foreach ($f in $script:Findings) {
            [void]$sb.AppendLine(('[{0}] {1}' -f $f.Level, $f.Title))
            if ($f.Detail) { foreach ($l in ($f.Detail -split "`n")) { [void]$sb.AppendLine('      ' + $l) } }
        }
        [System.IO.File]::WriteAllText($dlg.FileName, $sb.ToString())
    }
})

$form.Add_Shown({
    $script:Adb = Find-Adb
    if ($script:Adb) { [void](& $script:Adb start-server 2>&1) }
    Refresh-Devices
    if (-not $script:Adb) {
        $lblVerdict.ForeColor = $script:Colors.WARN
        $lblVerdict.Text = 'adb.exe not found - click "Browse..." and select it from your platform-tools folder.'
    }
})

[void]$form.ShowDialog()
