"""Finds a button by its name, on Windows itself: no picture and no AI, so "click Don't save" takes a moment.

Windows can list what's in the window you're using (the same list screen readers use). Only the names and places
of those things are read, only when you ask to click or be shown something, and they stay on this computer. If
nothing there goes by that name, screenuse.py looks at a picture instead.
"""
from __future__ import annotations

import json
import os
import re

import pc_control

SCRIPT = r"""
Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes
Add-Type 'using System; using System.Runtime.InteropServices; public class JarvisUi {
  [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
  [DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
  [DllImport("user32.dll", CharSet = CharSet.Unicode)] public static extern IntPtr FindWindow(string c, string t); }'
[JarvisUi]::SetProcessDPIAware() | Out-Null
$A = [System.Windows.Automation.AutomationElement]
$cache = New-Object System.Windows.Automation.CacheRequest
foreach ($p in @($A::NameProperty, $A::ControlTypeProperty, $A::BoundingRectangleProperty)) { $cache.Add($p) }
$seen = New-Object System.Windows.Automation.PropertyCondition($A::IsOffscreenProperty, $false)
$usable = New-Object System.Windows.Automation.PropertyCondition($A::IsEnabledProperty, $true)
$both = New-Object System.Windows.Automation.AndCondition($seen, $usable)
$out = New-Object System.Collections.ArrayList
$where = 0
foreach ($h in @([JarvisUi]::GetForegroundWindow(), [JarvisUi]::FindWindow('Shell_TrayWnd', $null))) {
  if ($h -ne [IntPtr]::Zero) {
    try {
      $root = $A::FromHandle($h)
      $scope = $cache.Activate()
      try { $all = $root.FindAll([System.Windows.Automation.TreeScope]::Descendants, $both) } finally { $scope.Dispose() }
      foreach ($e in $all) {
        $n = $e.Cached.Name
        if (-not $n -or $n.Length -gt 80) { continue }
        $r = $e.Cached.BoundingRectangle
        if ($r.IsEmpty -or $r.Width -lt 4 -or $r.Height -lt 4) { continue }
        [void]$out.Add(@{ n = $n; t = $e.Cached.ControlType.ProgrammaticName.Substring(12); x = [int]$r.X; y = [int]$r.Y; w = [int]$r.Width; h = [int]$r.Height; f = $where })
        if ($out.Count -ge 1200) { break }
      }
    } catch { }
  }
  $where++
}
ConvertTo-Json -Compress -InputObject @($out)
"""

PRESSABLE = {"Button", "Hyperlink", "MenuItem", "TabItem", "ListItem", "CheckBox", "RadioButton", "ComboBox", "SplitButton",
             "TreeItem", "Edit"}
# "the save button" is the thing called "Save"; the last word says what sort of thing it is
KINDS = {"button": ("Button", "SplitButton"), "link": ("Hyperlink",), "tab": ("TabItem",), "menu": ("MenuItem",),
         "icon": ("Button", "ListItem"), "box": ("Edit", "ComboBox", "CheckBox"), "bar": ("Edit",), "field": ("Edit",),
         "checkbox": ("CheckBox",), "option": ("MenuItem", "ListItem", "RadioButton"), "setting": ()}


def _plain(words: str) -> str:
    return " ".join(re.sub(r"[^a-z0-9]+", " ", words.lower().replace("'", "").replace("’", "")).split())


def match(wanted: str, things: list[dict]) -> dict | None:
    """The thing on screen that goes by this name, or None if it isn't clear."""
    words = _plain(wanted).split()
    while words and words[0] in ("the", "that", "my", "a", "on"):
        words = words[1:]
    sort: tuple = ()
    if len(words) > 1 and words[-1] in KINDS:
        sort = KINDS[words.pop()]
    name = " ".join(words)
    if not name:
        return None
    best, top = None, 61
    for thing in things:
        label = _plain(str(thing.get("n", "")))
        if not label:
            continue
        if label == name:
            score = 100
        elif f" {name} " in f" {label} " and len(label.split()) <= len(words) + 4:
            score = (82 if label.startswith(name) else 74) - 3 * (len(label.split()) - len(words))
        else:
            continue
        score += 10 if thing.get("t") in PRESSABLE else -6
        score += 8 if thing.get("t") in sort else 0
        score -= 4 * int(thing.get("f", 0))  # the window you're using beats the taskbar
        if score > top:
            best, top = thing, score
    return best


def find(wanted: str) -> dict | None:
    """{"x", "y", "label"} in real screen pixels, or None."""
    if os.name != "nt" or pc_control.DRY_RUN:
        return None
    try:
        things = json.loads(pc_control._powershell(SCRIPT) or "[]")
        found = match(wanted, [things] if isinstance(things, dict) else things)
    except Exception as err:  # noqa: BLE001 - the picture way still works
        pc_control._log(f"Couldn't list the window: {type(err).__name__}")
        return None
    if not found:
        return None
    return {"x": found["x"] + found["w"] // 2, "y": found["y"] + found["h"] // 2, "label": " ".join(str(found["n"]).split())[:60]}
