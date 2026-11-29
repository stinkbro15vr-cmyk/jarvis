# The little guy on Windows: a see-through window that floats over everything. buddy.py starts and stops him.
param([int]$Port = 8765, [int]$ParentId = 0)
$ErrorActionPreference = 'SilentlyContinue'
Add-Type -AssemblyName PresentationFramework, PresentationCore, WindowsBase

[xml]$xaml = @'
<Window xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation" xmlns:x="http://schemas.microsoft.com/winfx/2006/xaml"
        Title="JARVIS buddy" Width="250" Height="250" WindowStyle="None" AllowsTransparency="True" Background="Transparent"
        Topmost="True" ShowInTaskbar="False" ShowActivated="False" ResizeMode="NoResize">
  <Grid>
    <Border x:Name="Bubble" VerticalAlignment="Bottom" HorizontalAlignment="Center" Margin="4,0,4,132" MaxWidth="238" Padding="12,8"
            CornerRadius="14" Background="#F0061726" BorderBrush="#805FDCFF" BorderThickness="1" Opacity="0">
      <TextBlock x:Name="Words" Foreground="#F0F9FF" FontFamily="Segoe UI" FontSize="12.5" TextWrapping="Wrap" TextAlignment="Center" MaxHeight="96" TextTrimming="CharacterEllipsis"/>
    </Border>
    <Canvas x:Name="Guy" Width="130" Height="130" VerticalAlignment="Bottom" HorizontalAlignment="Center" Cursor="Hand" Background="#01000000">
      <Canvas.RenderTransform><TranslateTransform x:Name="Bob"/></Canvas.RenderTransform>
      <Ellipse x:Name="Halo" Canvas.Left="5" Canvas.Top="5" Width="120" Height="120" Opacity="0.55">
        <Ellipse.Fill><RadialGradientBrush><GradientStop x:Name="HaloIn" Color="#AA5FDCFF" Offset="0.35"/><GradientStop x:Name="HaloOut" Color="#005FDCFF" Offset="1"/></RadialGradientBrush></Ellipse.Fill>
      </Ellipse>
      <Ellipse x:Name="Ring" Canvas.Left="17" Canvas.Top="17" Width="96" Height="96" Stroke="#5FDCFF" StrokeThickness="2.5" StrokeDashArray="26 12 8 12" RenderTransformOrigin="0.5,0.5">
        <Ellipse.RenderTransform><RotateTransform x:Name="Spin"/></Ellipse.RenderTransform>
      </Ellipse>
      <Ellipse x:Name="Head" Canvas.Left="28" Canvas.Top="28" Width="74" Height="74" StrokeThickness="1.5" Stroke="#B05FDCFF">
        <Ellipse.Fill><RadialGradientBrush GradientOrigin="0.38,0.3" Center="0.5,0.5" RadiusX="0.7" RadiusY="0.7"><GradientStop Color="#1D5C86" Offset="0"/><GradientStop Color="#08233A" Offset="0.55"/><GradientStop Color="#020B16" Offset="1"/></RadialGradientBrush></Ellipse.Fill>
      </Ellipse>
      <Canvas x:Name="Face">
        <Canvas.RenderTransform><TranslateTransform x:Name="Look"/></Canvas.RenderTransform>
        <Rectangle x:Name="EyeL" Canvas.Left="47" Canvas.Top="52" Width="10" Height="18" RadiusX="5" RadiusY="5" Fill="#BFF2FF" RenderTransformOrigin="0.5,0.5"><Rectangle.RenderTransform><ScaleTransform x:Name="BlinkL"/></Rectangle.RenderTransform></Rectangle>
        <Rectangle x:Name="EyeR" Canvas.Left="73" Canvas.Top="52" Width="10" Height="18" RadiusX="5" RadiusY="5" Fill="#BFF2FF" RenderTransformOrigin="0.5,0.5"><Rectangle.RenderTransform><ScaleTransform x:Name="BlinkR"/></Rectangle.RenderTransform></Rectangle>
        <Rectangle x:Name="Mouth" Canvas.Left="55" Canvas.Top="80" Width="20" Height="3" RadiusX="1.5" RadiusY="1.5" Fill="#BFF2FF" Opacity="0.8"/>
      </Canvas>
    </Canvas>
  </Grid>
</Window>
'@
$window = [Windows.Markup.XamlReader]::Load((New-Object System.Xml.XmlNodeReader $xaml))
$ui = @{}
foreach ($n in 'Bubble','Words','Guy','Bob','Halo','HaloIn','HaloOut','Ring','Spin','Head','Look','EyeL','EyeR','BlinkL','BlinkR','Mouth') { $ui[$n] = $window.FindName($n) }
$area = [System.Windows.SystemParameters]::WorkArea
$window.Left = $area.Right - 262; $window.Top = $area.Bottom - 256

$colors = @{ idle = '#5FDCFF'; listening = '#46F0A8'; thinking = '#FFBD5C'; speaking = '#8FE8FF' }
$script:mood = 'idle'; $script:said = $null; $script:until = [DateTime]::MinValue; $script:fails = 0; $script:tick = 0; $script:busyAsk = $false
$random = New-Object Random

function Set-Mood($name) {
    if ($script:mood -eq $name) { return }
    $script:mood = $name
    $c = [Windows.Media.ColorConverter]::ConvertFromString($colors[$name])
    $brush = New-Object Windows.Media.SolidColorBrush $c
    $ui.Ring.Stroke = $brush; $ui.Head.Stroke = $brush
    $ui.HaloIn.Color = [Windows.Media.Color]::FromArgb(170, $c.R, $c.G, $c.B)
    $ui.HaloOut.Color = [Windows.Media.Color]::FromArgb(0, $c.R, $c.G, $c.B)
}

# he floats, his ring turns, he blinks, looks about while thinking and moves his mouth while talking
$clock = [Diagnostics.Stopwatch]::StartNew()
$anim = New-Object Windows.Threading.DispatcherTimer
$anim.Interval = [TimeSpan]::FromMilliseconds(33)
$anim.Add_Tick({
    $t = $clock.Elapsed.TotalSeconds; $script:tick++
    $ui.Bob.Y = [Math]::Sin($t * 1.8) * 4
    $speed = @{ idle = 28; listening = 90; thinking = 260; speaking = 140 }[$script:mood]
    $ui.Spin.Angle = ($ui.Spin.Angle + $speed * 0.033) % 360
    $blink = if (($t % 4.2) -lt 0.13) { 0.12 } else { 1 }
    $big = if ($script:mood -eq 'listening') { 1.18 } else { 1 }
    $ui.BlinkL.ScaleY = $blink * $big; $ui.BlinkR.ScaleY = $blink * $big; $ui.BlinkL.ScaleX = $big; $ui.BlinkR.ScaleX = $big
    $ui.Look.X = if ($script:mood -eq 'thinking') { [Math]::Sin($t * 4) * 6 } else { 0 }
    if ($script:mood -eq 'speaking') { if ($script:tick % 3 -eq 0) { $h = 3 + $random.Next(0, 11); $ui.Mouth.Height = $h; $ui.Mouth.RadiusY = $h / 2; [Windows.Controls.Canvas]::SetTop($ui.Mouth, 81.5 - $h / 2) } }
    else { $ui.Mouth.Height = 3; $ui.Mouth.RadiusY = 1.5; [Windows.Controls.Canvas]::SetTop($ui.Mouth, 80) }
    $ui.Halo.Opacity = if ($script:mood -eq 'idle') { 0.45 + [Math]::Sin($t * 1.3) * 0.1 } else { 0.75 + [Math]::Sin($t * 7) * 0.2 }
    $want = if ([DateTime]::Now -lt $script:until) { 1 } else { 0 }
    $ui.Bubble.Opacity += ($want - $ui.Bubble.Opacity) * 0.25
})

# ask JARVIS what he's doing, without ever freezing the animation
$web = New-Object Net.WebClient
$web.Encoding = [Text.Encoding]::UTF8
$web.Add_DownloadStringCompleted({
    param($s, $e)
    $script:busyAsk = $false
    if ($e.Error) { $script:fails++; if ($script:fails -gt 40) { $window.Close() }; return }
    $script:fails = 0
    $d = $e.Result | ConvertFrom-Json
    Set-Mood $d.mood
    if ($null -eq $script:said) { $script:said = if ($d.fresh) { -1 } else { $d.said } }  # only something said just now is shown on arrival
    if ($d.said -ne $script:said) {
        $script:said = $d.said
        $ui.Words.Text = $d.words; $script:until = [DateTime]::Now.AddSeconds([Math]::Min(14, 3 + $d.words.Length / 16))
    }
})
$poll = New-Object Windows.Threading.DispatcherTimer
$poll.Interval = [TimeSpan]::FromMilliseconds(350)
$poll.Add_Tick({
    if ($ParentId -and -not (Get-Process -Id $ParentId -ErrorAction SilentlyContinue)) { $window.Close(); return }
    if (-not $script:busyAsk) { $script:busyAsk = $true; $web.Headers['X-Jarvis'] = '1'; $web.DownloadStringAsync([Uri]"http://127.0.0.1:$Port/api/buddy") }
})

function Send-Action($name) {
    $send = New-Object Net.WebClient
    $send.Headers['Content-Type'] = 'application/json'
    $send.UploadStringAsync([Uri]"http://127.0.0.1:$Port/api/action", 'POST', "{""action"":""$name""}")
}
# one click talks, two open the big screen, dragging moves him
$single = New-Object Windows.Threading.DispatcherTimer
$single.Interval = [TimeSpan]::FromMilliseconds(300)
$single.Add_Tick({ $single.Stop(); Send-Action 'buddy_talk' })
$ui.Guy.Add_MouseLeftButtonDown({
    param($s, $e)
    if ($e.ClickCount -ge 2) { $single.Stop(); Send-Action 'buddy_open'; return }
    $x = $window.Left; $y = $window.Top
    $window.DragMove()
    if ([Math]::Abs($window.Left - $x) + [Math]::Abs($window.Top - $y) -lt 4) { $single.Start() }
})
$menu = New-Object Windows.Controls.ContextMenu
foreach ($item in @(@('Talk', 'buddy_talk'), @('Open JARVIS', 'buddy_open'), @('Hide him', 'buddy_hide'), @('Close JARVIS', 'buddy_quit'))) {
    $m = New-Object Windows.Controls.MenuItem; $m.Header = $item[0]; $m.Tag = $item[1]
    $m.Add_Click({ param($s, $e) Send-Action $s.Tag })
    [void]$menu.Items.Add($m)
}
$ui.Guy.ContextMenu = $menu
$anim.Start(); $poll.Start()
[void]$window.ShowDialog()
