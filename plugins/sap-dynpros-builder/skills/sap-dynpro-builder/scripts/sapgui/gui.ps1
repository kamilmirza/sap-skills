# SAP GUI for Windows scripting helper for what the sap-ui-automation tools do not offer: element properties such as
# Tooltip, tooltips of a whole area, window resize (ResizeWorkingPane), a virtual key, a screenshot to a file
# (PrintWindow), and a press that may block (SE51 Layout keeps the session busy while the layout editor is open,
# so run that one in a background process). winshot/winclose work on any desktop window through
# UI Automation, without SAP GUI scripting.
# Usage: powershell -NoProfile -File gui.ps1 <command> [-Connection 0] [-Session 1] [-Id wnd[0]/usr/...] ...
#   -Session is N of the session id .../ses[N] of the SAP GUI scripting session (not a position: ids stay when a session closes).
#   props    -Id <id> [-Names Type,Text,Tooltip,DefaultTooltip,IconName]   one element
#   tree     [-Id wnd[0]] [-Rows <depth, default 3>]                         Id, Type, Text of every element below
#   call     -Id <id> -Name <method> [-Value 'arg1;arg2']                   any method (ints and true/false converted)
#   setprop  -Id <id> -Name <property> -Value <value>                       any property
#   (props/call/setprop names may be paths: VerticalScrollbar.Position, Columns.ElementAt(1).Width)
#   ctxmenu  -Id <id> [-Value <entry text>]                                 open its context menu, list it, choose
#   newsession                                                              open a new session (like /o) from this one
#   tooltips [-Id wnd[0]/usr]                                                every element below with a tooltip
#   resize   -Cols <n> -Rows <n>                                             restore wnd[0], then size its working pane
#   vkey     -Key <n> [-Id wnd[0]]
#   press    -Id <id>        select    -Id <radio or checkbox id>        text -Id <id> -Value <text>
#   rowsel   -Id <table control id> [-Rows n]                                 Selected flag of the first visible rows
#   shot     -File <path.png> [-Id wnd[0]]                                    SAP window screenshot
#   winshot  -Process <name> -File <path.png>                                 top window of a process, from the screen
#   winclose -Process <name>                                                  close the top windows of a process
param(
    [Parameter(Mandatory = $true, Position = 0)]
    [ValidateSet('props', 'tree', 'call', 'setprop', 'newsession', 'ctxmenu', 'tooltips', 'resize', 'vkey', 'press', 'select', 'rowsel', 'text', 'shot', 'winshot', 'winclose')][string]$Command,
    [int]$Connection = 0,
    [int]$Session = 1,
    [string]$Id = '',
    [string]$Name = '',
    [string]$Names = 'Type,Text,Tooltip,DefaultTooltip,IconName',
    [int]$Cols = 0,
    [int]$Rows = 0,
    [int]$Key = -1,
    [string]$Value = '',
    [string]$File = '',
    [string]$Process = ''
)
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.Encoding]::UTF8  # menu texts reach Node unchanged

if ($Command -in 'winshot', 'winclose') {
    Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes, System.Drawing
    $ae = [System.Windows.Automation.AutomationElement]
    $ids = @(Get-Process $Process -ErrorAction Stop | ForEach-Object Id)
    $windows = @($ae::RootElement.FindAll([System.Windows.Automation.TreeScope]::Children,
            [System.Windows.Automation.Condition]::TrueCondition) | Where-Object { $ids -contains $_.Current.ProcessId })
    if (-not $windows) { throw "no window of $Process" }
    foreach ($window in $windows) {
        $r = $window.Current.BoundingRectangle
        if ($Command -eq 'winclose') {
            $window.GetCurrentPattern([System.Windows.Automation.WindowPattern]::Pattern).Close()
            "closed '$($window.Current.Name)'"
            continue
        }
        # PrintWindow (PW_RENDERFULLCONTENT) draws the window even when other windows cover it.
        Add-Type -Namespace Win -Name Print -MemberDefinition '[DllImport("user32.dll")] public static extern bool PrintWindow(IntPtr hwnd, IntPtr hdc, uint flags);'
        $bitmap = New-Object System.Drawing.Bitmap([int]$r.Width, [int]$r.Height)
        $graphics = [System.Drawing.Graphics]::FromImage($bitmap)
        $hdc = $graphics.GetHdc()
        $drawn = [Win.Print]::PrintWindow([IntPtr]$window.Current.NativeWindowHandle, $hdc, 2)
        $graphics.ReleaseHdc($hdc)
        if (-not $drawn) { throw 'PrintWindow failed' }
        $bitmap.Save($File, [System.Drawing.Imaging.ImageFormat]::Png)
        "saved '$($window.Current.Name)' $([int]$r.Width)x$([int]$r.Height) to $File"
        break
    }
    return
}

# Late bound through [System.__ComObject] as the sap-ui-automation host does: $o.GetType() would need a type library
# (TYPE_E_CANTLOADLIBRARY). "SAPGUI" is a running-object-table name, bound as a moniker from the system folder.
$COM = [System.__ComObject]
$flags = [Reflection.BindingFlags]
$READ = $flags::GetProperty -bor $flags::InvokeMethod
function Call($o, [string]$name, [object[]]$arguments = @()) { , $COM.InvokeMember($name, $flags::InvokeMethod, $null, $o, $arguments) }
# Missing properties are normal while walking elements; a property the caller named in -Names must exist
$strict = $false
function Get($o, [string]$name) {
    try { , $COM.InvokeMember($name, $READ, $null, $o, $null) }
    catch { if ($strict) { [Console]::Error.WriteLine("cannot read ${name}: $($_.Exception.GetBaseException().Message)"); exit 1 }; $null }
}
function Put($o, [string]$name, $value) { [void]$COM.InvokeMember($name, $flags::SetProperty, $null, $o, [object[]]@(, $value)) }

[Environment]::CurrentDirectory = [Environment]::SystemDirectory
$engine = Call ([System.Runtime.InteropServices.Marshal]::BindToMoniker('SAPGUI')) 'GetScriptingEngine'
$target = $null
$connections = Get $engine 'Children'
for ($c = 0; $c -lt (Get $connections 'Count') -and -not $target; $c++) {
    $sessions = Get (Call $connections 'ElementAt' @($c)) 'Children'
    for ($s = 0; $s -lt (Get $sessions 'Count'); $s++) {
        $candidate = Call $sessions 'ElementAt' @($s)
        if ((Get $candidate 'Id') -like "*/con[[]$Connection]/ses[[]$Session]") { $target = $candidate; break }
    }
}
if (-not $target) { throw "no session con[$Connection]/ses[$Session]" }
# Names may be paths: VerticalScrollbar.Position, Columns.ElementAt(1).Width (a token Name(n) is a method call).
function Walk-Path($o, [string[]]$tokens) {
    foreach ($token in $tokens) {
        if ($token -match '^(\w+)\((-?\d+)\)$') { $o = Call $o $Matches[1] @([int]$Matches[2]) } else { $o = Get $o $token }
    }
    , $o
}
function Parent-Of($o, [string]$path) {
    $tokens = $path.Split('.')
    if ($tokens.Count -gt 1) { $o = Walk-Path $o $tokens[0..($tokens.Count - 2)] }
    , $o
}
function Last-Of([string]$path) { $path.Split('.')[-1] }
function Convert-Arg([string]$text) {
    if ($text -match '^-?\d+$') { return [int]$text }
    if ($text -in 'true', 'false') { return $text -eq 'true' }
    $text
}
function Dump($element, [int]$depth, [string]$indent) {
    "{0}{1} | {2} | {3}" -f $indent, (Get $element 'Id'), (Get $element 'Type'), (Get $element 'Text')
    if ($depth -gt 0 -and (Get $element 'ContainerType')) {
        $children = Get $element 'Children'
        for ($i = 0; $i -lt (Get $children 'Count'); $i++) { Dump (Call $children 'ElementAt' @($i)) ($depth - 1) "$indent  " }
    }
}

function Find([string]$path) { Call $target 'findById' @($path) }
function Walk($element, [int]$depth) {
    $tip = Get $element 'Tooltip'; $default = Get $element 'DefaultTooltip'
    if ($tip -or $default) { "{0} | {1} | text={2} | tooltip={3} | default={4}" -f (Get $element 'Id'), (Get $element 'Type'), (Get $element 'Text'), $tip, $default }
    if ($depth -gt 0 -and (Get $element 'ContainerType')) {
        $children = Get $element 'Children'
        for ($i = 0; $i -lt (Get $children 'Count'); $i++) { Walk (Call $children 'ElementAt' @($i)) ($depth - 1) }
    }
}
$element = if ($Id) { $Id } else { 'wnd[0]' }

switch ($Command) {
    'props' { $strict = $PSBoundParameters.ContainsKey('Names'); ($Names.Split(',') | ForEach-Object { "$_=" + (Walk-Path (Find $Id) $_.Split('.')) }) -join ' | ' }
    'tree' { Dump (Find $element) $(if ($Rows) { $Rows } else { 3 }) '' }
    'call' {
        $arguments = @(if ($Value) { $Value.Split(';') | ForEach-Object { Convert-Arg $_ } })
        $result = Call (Parent-Of (Find $Id) $Name) (Last-Of $Name) $arguments
        "called $Id.$Name($($arguments -join ', '))" + $(if ($null -ne $result -and "$result") { " = $result" } else { '' })
    }
    'setprop' { Put (Parent-Of (Find $Id) $Name) (Last-Of $Name) (Convert-Arg $Value); "set $Id.$Name = $Value" }
    'ctxmenu' {
        # The menu of a screen element hangs on the user area, whichever element it was opened on.
        Call (Find $Id) 'ShowContextMenu' | Out-Null
        $area = Find (($Id -split '/')[0] + '/usr')
        $entries = Get (Get $area 'CurrentContextMenu') 'Children'
        for ($i = 0; $i -lt (Get $entries 'Count'); $i++) { "entry ${i}: " + (Get (Call $entries 'ElementAt' @($i)) 'Text') }
        if ($Value) { Call $area 'SelectContextMenuItemByText' @($Value) | Out-Null; "chose $Value" }
    }
    'newsession' { Call $target 'CreateSession' | Out-Null; "asked ses[$Session] for a new session" }
    'tooltips' { Walk (Find ($(if ($Id) { $Id } else { 'wnd[0]/usr' }))) 8 }
    'resize' {
        $window = Find 'wnd[0]'
        Call $window 'Restore' | Out-Null
        Call $window 'ResizeWorkingPane' @($Cols, $Rows, $false) | Out-Null
        "wnd[0] restored, working pane $Cols x $Rows"
    }
    'vkey' { Call (Find $element) 'SendVKey' @($Key) | Out-Null; "sent VKey $Key to $element" }
    'press' { Call (Find $Id) 'Press' | Out-Null; "pressed $Id" }
    'select' { Call (Find $Id) 'Select' | Out-Null; "selected $Id" }
    'rowsel' {
        $tableRows = Get (Find $Id) 'Rows'  # not $rows: that is the parameter [int]$Rows
        for ($i = 0; $i -lt [Math]::Min((Get $tableRows 'Count'), $(if ($Rows) { $Rows } else { 5 })); $i++) {
            "row ${i}: selected=" + (Get (Call $tableRows 'ElementAt' @($i)) 'Selected')
        }
    }
    'text' { Put (Find $Id) 'Text' $Value; "set $Id" }
    'shot' {
        if (-not $File) { throw 'shot needs -File' }
        # Not GuiFrameWindow.HardCopy: it copies the screen, so whatever covers the SAP window lands in the picture.
        Add-Type -AssemblyName System.Drawing
        Add-Type -Namespace Win -Name Shot -MemberDefinition @'
[StructLayout(LayoutKind.Sequential)] public struct Rect { public int Left, Top, Right, Bottom; }
[DllImport("user32.dll")] public static extern bool IsIconic(IntPtr hwnd);
[DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr hwnd, int command);
[DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr hwnd, out Rect rect);
[DllImport("user32.dll")] public static extern bool PrintWindow(IntPtr hwnd, IntPtr hdc, uint flags);
'@
        $handle = [IntPtr][int](Get (Find $element) 'Handle')
        # A minimized window draws nothing: restore it without taking the focus (SW_SHOWNOACTIVATE).
        if ([Win.Shot]::IsIconic($handle)) { [void][Win.Shot]::ShowWindow($handle, 4); Start-Sleep -Milliseconds 800 }
        $r = New-Object Win.Shot+Rect
        [void][Win.Shot]::GetWindowRect($handle, [ref]$r)
        $bitmap = New-Object System.Drawing.Bitmap(($r.Right - $r.Left), ($r.Bottom - $r.Top))
        $graphics = [System.Drawing.Graphics]::FromImage($bitmap)
        $hdc = $graphics.GetHdc()
        $drawn = [Win.Shot]::PrintWindow($handle, $hdc, 2)
        $graphics.ReleaseHdc($hdc)
        if (-not $drawn) { throw 'PrintWindow failed' }
        $bitmap.Save($File, [System.Drawing.Imaging.ImageFormat]::Png)
        "saved $File $($bitmap.Width)x$($bitmap.Height)"
    }
}
