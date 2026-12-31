# -*- coding: utf-8 -*-
"""Poché dialogs: one family of windows instead of TaskDialogs and stock lists.

    choose(title, options, ...)      option cards          -> key | None
    pick(rows, title, ...)           searchable list       -> key | [keys] | None
    ask_text(title, prompt, ...)     one text field        -> text | None
    confirm(title, message, ...)     yes / cancel          -> bool
    notice(title, message, ...)      information           -> None
    wait(title, finished, ...)       runs outside Revit    -> "finished" | "too long" | None

Design: paper card on a soft shadow, no window chrome, section color
(terracotta for Sheets) on the poché mark, focus and hover; ink primary
button; caps eyebrow; hairline rules. Esc closes, Enter accepts,
drag anywhere on the header.

Scripts can also build their own window on the same chrome:
    class W(PocheWindow): ...  PocheWindow(title, body_xaml, buttons, ...)
"""
from pyrevit import forms
import poche_ui as ui

PAPER, CARD, INK, MUTED, RULE = u"#F7F6F3", u"#FFFDF9", u"#1B2430", u"#6B6F76", u"#E6E0D7"


def esc(t):
    return (u"%s" % (t if t is not None else u"")).replace(u"&", u"&amp;").replace(u"<", u"&lt;") \
        .replace(u">", u"&gt;").replace(u'"', u"&quot;").replace(u"\n", u"&#10;")


def spaced(t):
    """Letter-spaced caps (WPF TextBlock has no letter spacing)."""
    return u" ".join(t.upper())


STYLES = u"""
<Style x:Key="Primary" TargetType="Button">
  <Setter Property="Cursor" Value="Hand"/><Setter Property="FocusVisualStyle" Value="{x:Null}"/>
  <Setter Property="Foreground" Value="#FFFFFF"/><Setter Property="FontWeight" Value="SemiBold"/>
  <Setter Property="MinWidth" Value="112"/><Setter Property="Height" Value="36"/><Setter Property="Margin" Value="10,0,0,0"/>
  <Setter Property="Template"><Setter.Value><ControlTemplate TargetType="Button">
    <Border x:Name="b" Background="@BTN@" CornerRadius="8" Padding="18,0">
      <ContentPresenter HorizontalAlignment="Center" VerticalAlignment="Center"/></Border>
    <ControlTemplate.Triggers>
      <Trigger Property="IsMouseOver" Value="True"><Setter TargetName="b" Property="Background" Value="@BTNHOVER@"/></Trigger>
      <Trigger Property="IsEnabled" Value="False"><Setter TargetName="b" Property="Opacity" Value="0.35"/></Trigger>
    </ControlTemplate.Triggers></ControlTemplate></Setter.Value></Setter>
</Style>
<Style x:Key="Danger" TargetType="Button" BasedOn="{StaticResource Primary}">
  <Setter Property="Template"><Setter.Value><ControlTemplate TargetType="Button">
    <Border x:Name="b" Background="#9B2C2C" CornerRadius="8" Padding="18,0">
      <ContentPresenter HorizontalAlignment="Center" VerticalAlignment="Center"/></Border>
    <ControlTemplate.Triggers>
      <Trigger Property="IsMouseOver" Value="True"><Setter TargetName="b" Property="Background" Value="#7F2020"/></Trigger>
    </ControlTemplate.Triggers></ControlTemplate></Setter.Value></Setter>
</Style>
<Style x:Key="Secondary" TargetType="Button">
  <Setter Property="Cursor" Value="Hand"/><Setter Property="FocusVisualStyle" Value="{x:Null}"/>
  <Setter Property="Foreground" Value="#1B2430"/><Setter Property="MinWidth" Value="96"/><Setter Property="Height" Value="36"/>
  <Setter Property="Margin" Value="10,0,0,0"/>
  <Setter Property="Template"><Setter.Value><ControlTemplate TargetType="Button">
    <Border x:Name="b" Background="Transparent" BorderBrush="#CFC9BF" BorderThickness="1" CornerRadius="8" Padding="16,0">
      <ContentPresenter HorizontalAlignment="Center" VerticalAlignment="Center"/></Border>
    <ControlTemplate.Triggers>
      <Trigger Property="IsMouseOver" Value="True"><Setter TargetName="b" Property="Background" Value="#EDE9E2"/></Trigger>
    </ControlTemplate.Triggers></ControlTemplate></Setter.Value></Setter>
</Style>
<Style x:Key="Link" TargetType="Button">
  <Setter Property="Cursor" Value="Hand"/><Setter Property="FocusVisualStyle" Value="{x:Null}"/>
  <Setter Property="Foreground" Value="#6B6F76"/><Setter Property="Margin" Value="0,0,14,0"/>
  <Setter Property="Template"><Setter.Value><ControlTemplate TargetType="Button">
    <TextBlock x:Name="t" Text="{TemplateBinding Content}" Foreground="{TemplateBinding Foreground}" VerticalAlignment="Center"/>
    <ControlTemplate.Triggers>
      <Trigger Property="IsMouseOver" Value="True"><Setter TargetName="t" Property="Foreground" Value="@ACCENT@"/>
        <Setter TargetName="t" Property="TextDecorations" Value="Underline"/></Trigger>
    </ControlTemplate.Triggers></ControlTemplate></Setter.Value></Setter>
</Style>
<Style x:Key="Close" TargetType="Button">
  <Setter Property="Cursor" Value="Hand"/><Setter Property="FocusVisualStyle" Value="{x:Null}"/><Setter Property="IsTabStop" Value="False"/>
  <Setter Property="Template"><Setter.Value><ControlTemplate TargetType="Button">
    <Border x:Name="b" Background="Transparent" CornerRadius="6" Width="30" Height="30">
      <Path x:Name="x" Data="M0,0 L10,10 M10,0 L0,10" Stroke="#8A8E95" StrokeThickness="1.4"
            HorizontalAlignment="Center" VerticalAlignment="Center"/></Border>
    <ControlTemplate.Triggers>
      <Trigger Property="IsMouseOver" Value="True"><Setter TargetName="b" Property="Background" Value="#EDE9E2"/>
        <Setter TargetName="x" Property="Stroke" Value="#1B2430"/></Trigger>
    </ControlTemplate.Triggers></ControlTemplate></Setter.Value></Setter>
</Style>
<Style x:Key="Card" TargetType="Button">
  <Setter Property="Cursor" Value="Hand"/><Setter Property="FocusVisualStyle" Value="{x:Null}"/>
  <Setter Property="Margin" Value="0,0,0,8"/><Setter Property="HorizontalContentAlignment" Value="Stretch"/>
  <Setter Property="Template"><Setter.Value><ControlTemplate TargetType="Button">
    <Border x:Name="b" Background="#FFFDF9" BorderBrush="#E6E0D7" BorderThickness="1" CornerRadius="10" Padding="0,12,16,12">
      <Grid><Grid.ColumnDefinitions><ColumnDefinition Width="Auto"/><ColumnDefinition Width="*"/><ColumnDefinition Width="Auto"/></Grid.ColumnDefinitions>
        <Rectangle x:Name="m" Width="3" Margin="0,0,15,0" Fill="#DDD7CD"/>
        <ContentPresenter Grid.Column="1" VerticalAlignment="Center"/>
        <Path x:Name="ch" Grid.Column="2" Data="M0,0 L5,5 L0,10" Stroke="#C2BCB1" StrokeThickness="1.5"
              VerticalAlignment="Center" Margin="14,0,0,0"/></Grid></Border>
    <ControlTemplate.Triggers>
      <Trigger Property="IsMouseOver" Value="True"><Setter TargetName="b" Property="BorderBrush" Value="@ACCENT@"/>
        <Setter TargetName="b" Property="Background" Value="#FFFFFF"/><Setter TargetName="m" Property="Fill" Value="@ACCENT@"/>
        <Setter TargetName="ch" Property="Stroke" Value="@ACCENT@"/></Trigger>
      <Trigger Property="IsKeyboardFocused" Value="True"><Setter TargetName="b" Property="BorderBrush" Value="@ACCENT@"/>
        <Setter TargetName="m" Property="Fill" Value="@ACCENT@"/></Trigger>
      <Trigger Property="IsPressed" Value="True"><Setter TargetName="b" Property="Background" Value="#F3EEE6"/></Trigger>
    </ControlTemplate.Triggers></ControlTemplate></Setter.Value></Setter>
</Style>
<Style x:Key="Chip" TargetType="Button">
  <Setter Property="Cursor" Value="Hand"/><Setter Property="FocusVisualStyle" Value="{x:Null}"/><Setter Property="IsTabStop" Value="False"/>
  <Setter Property="Margin" Value="0,0,6,6"/>
  <Setter Property="Template"><Setter.Value><ControlTemplate TargetType="Button">
    <Border x:Name="b" Background="#FFFDF9" BorderBrush="#DCD6CC" BorderThickness="1" CornerRadius="6" Padding="10,4">
      <TextBlock x:Name="t" Text="{TemplateBinding Content}" Foreground="#1B2430" FontSize="12.5"/></Border>
    <ControlTemplate.Triggers>
      <Trigger Property="IsMouseOver" Value="True"><Setter TargetName="b" Property="BorderBrush" Value="@ACCENT@"/></Trigger>
      <Trigger Property="Tag" Value="on"><Setter TargetName="b" Property="Background" Value="@ACCENT@"/>
        <Setter TargetName="b" Property="BorderBrush" Value="@ACCENT@"/><Setter TargetName="t" Property="Foreground" Value="#FFFFFF"/></Trigger>
    </ControlTemplate.Triggers></ControlTemplate></Setter.Value></Setter>
</Style>
<Style TargetType="TextBox">
  <Setter Property="Foreground" Value="#1B2430"/><Setter Property="CaretBrush" Value="#1B2430"/>
  <Setter Property="Template"><Setter.Value><ControlTemplate TargetType="TextBox">
    <Border x:Name="b" Background="#FFFFFF" BorderBrush="#D6D0C6" BorderThickness="1" CornerRadius="8" Padding="10,8">
      <ScrollViewer x:Name="PART_ContentHost" VerticalAlignment="Center"/></Border>
    <ControlTemplate.Triggers>
      <Trigger Property="IsMouseOver" Value="True"><Setter TargetName="b" Property="BorderBrush" Value="#BDB6AA"/></Trigger>
      <Trigger Property="IsKeyboardFocused" Value="True"><Setter TargetName="b" Property="BorderBrush" Value="@ACCENT@"/></Trigger>
    </ControlTemplate.Triggers></ControlTemplate></Setter.Value></Setter>
</Style>
<Style x:Key="Clear" TargetType="ScrollBar">
  <Setter Property="Width" Value="12"/>
  <Setter Property="Template"><Setter.Value><ControlTemplate TargetType="ScrollBar">
    <Border Background="#EAE5DC" CornerRadius="6"><Track x:Name="PART_Track" IsDirectionReversed="True"><Track.Thumb><Thumb><Thumb.Template>
      <ControlTemplate TargetType="Thumb"><Border Background="#8A8E95" CornerRadius="4" Margin="2"/></ControlTemplate>
    </Thumb.Template></Thumb></Track.Thumb></Track></Border></ControlTemplate></Setter.Value></Setter>
</Style>
<Style x:Key="Thin" TargetType="ScrollBar">
  <Setter Property="Width" Value="10"/>
  <Setter Property="Template"><Setter.Value><ControlTemplate TargetType="ScrollBar">
    <Track x:Name="PART_Track" IsDirectionReversed="True"><Track.Thumb><Thumb><Thumb.Template>
      <ControlTemplate TargetType="Thumb"><Border Background="#D6D0C6" CornerRadius="3" Margin="3,2"/></ControlTemplate>
    </Thumb.Template></Thumb></Track.Thumb></Track></ControlTemplate></Setter.Value></Setter>
</Style>
"""

CHROME = u"""<Window xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation"
        xmlns:x="http://schemas.microsoft.com/winfx/2006/xaml"
        Title="@WTITLE@" Width="@WIDTH@" SizeToContent="Height" WindowStartupLocation="CenterScreen"
        WindowStyle="None" AllowsTransparency="True" Background="Transparent" ResizeMode="NoResize"
        Topmost="True" ShowInTaskbar="False" UseLayoutRounding="True" TextOptions.TextFormattingMode="Display"
        FontFamily="Lexend, Segoe UI" FontSize="13" Foreground="#1B2430">
  <Window.Resources>@STYLES@</Window.Resources>
  <Window.Triggers><EventTrigger RoutedEvent="Window.Loaded"><BeginStoryboard><Storyboard>
    <DoubleAnimation Storyboard.TargetProperty="Opacity" From="0" To="1" Duration="0:0:0.14"/>
  </Storyboard></BeginStoryboard></EventTrigger></Window.Triggers>
  <Border Margin="22" Background="#F7F6F3" CornerRadius="14" BorderBrush="#E2DCD2" BorderThickness="1">
    <Border.Effect><DropShadowEffect BlurRadius="30" ShadowDepth="8" Direction="270" Opacity="0.20" Color="#1B2430"/></Border.Effect>
    <Grid>
      <Grid.RowDefinitions><RowDefinition Height="Auto"/><RowDefinition Height="@BODYROW@"/><RowDefinition Height="Auto"/></Grid.RowDefinitions>
      <Grid x:Name="drag_area" Background="Transparent" Margin="28,22,16,0">
        <Grid.ColumnDefinitions><ColumnDefinition Width="*"/><ColumnDefinition Width="Auto"/></Grid.ColumnDefinitions>
        <StackPanel>
          <StackPanel Orientation="Horizontal" Margin="0,0,0,10">
            <Canvas Width="20" Height="11" VerticalAlignment="Center" Margin="0,0,9,0">
              <Rectangle Width="7" Height="11" Fill="@ACCENT@"/>
              <Rectangle Canvas.Left="13" Width="7" Height="11" Fill="@ACCENT@"/>
              <Rectangle Canvas.Left="7" Canvas.Top="5" Width="6" Height="1" Fill="@ACCENT@"/>
            </Canvas>
            <TextBlock Text="@EYEBROW@" Foreground="#6B6F76" FontFamily="Jost, Segoe UI" FontSize="10.5"
                       FontWeight="Medium" VerticalAlignment="Center"/>
          </StackPanel>
          <TextBlock x:Name="title_tb" Text="@TITLE@" FontFamily="Jost, Segoe UI" FontSize="21" FontWeight="Medium"
                     Foreground="#1B2430" TextWrapping="Wrap"/>
          <TextBlock x:Name="message_tb" Text="@MESSAGE@" Foreground="#5D6168" TextWrapping="Wrap" Margin="0,6,0,0"
                     LineHeight="19" Visibility="@MSGVIS@"/>
        </StackPanel>
        <Button x:Name="close_b" Grid.Column="1" Style="{StaticResource Close}" VerticalAlignment="Top" Margin="8,-4,0,0"/>
      </Grid>
      <Border Grid.Row="1" Padding="@BODYPAD@">@BODY@</Border>
      <Border Grid.Row="2" Background="#F0EDE7" CornerRadius="0,0,14,14" BorderBrush="#E6E0D7" BorderThickness="0,1,0,0"
              Padding="28,14,22,14" Visibility="@FOOTVIS@">
        <Grid><Grid.ColumnDefinitions><ColumnDefinition Width="*"/><ColumnDefinition Width="Auto"/></Grid.ColumnDefinitions>
          <StackPanel Orientation="Horizontal" VerticalAlignment="Center">@LINKS@
            <TextBlock x:Name="foot_tb" Text="@FOOT@" Foreground="#8A8E95" FontSize="12" VerticalAlignment="Center"/></StackPanel>
          <StackPanel Grid.Column="1" Orientation="Horizontal">@BUTTONS@</StackPanel>
        </Grid>
      </Border>
    </Grid>
  </Border>
</Window>"""


# A long body scrolls between the header and the buttons, which stay in sight. The bar has the room beside the content.
SCROLL = (u'<ScrollViewer x:Name="scroll_sv" VerticalScrollBarVisibility="Auto" HorizontalScrollBarVisibility="Disabled" Focusable="False" '
          u'Padding="0,0,16,0"><ScrollViewer.Resources><Style TargetType="ScrollBar" BasedOn="{StaticResource Clear}"/></ScrollViewer.Resources>'
          u'%s</ScrollViewer>')


def _accent(section):
    return ui.MATERIALS.get(section, section if (section or u"").startswith(u"#") else ui.MATERIALS["sheets"])


def build_xaml(title, body, buttons=(), message=None, eyebrow=u"Print Sets", section="sheets",
               width=560, links=u"", foot=u"", scroll=False):
    """buttons: [(name, label, kind)]  kind: primary | secondary | danger. scroll = the body may be longer than the screen."""
    styles = {u"primary": u"Primary", u"secondary": u"Secondary", u"danger": u"Danger"}
    btn = u"".join(u'<Button x:Name="%s" Content="%s" Style="{StaticResource %s}"/>'
                   % (n, esc(l), styles.get(k, u"Secondary")) for n, l, k in buttons)
    acc = _accent(section)
    x = CHROME
    for k, v in ((u"@STYLES@", STYLES), (u"@BODYROW@", u"*" if scroll else u"Auto"),
                 (u"@BODYPAD@", u"28,18,12,22" if scroll else u"28,18,28,22"), (u"@BODY@", SCROLL.replace(u"%s", body) if scroll else body), (u"@BUTTONS@", btn), (u"@LINKS@", links),
                 (u"@WTITLE@", esc(u"Poché · " + title)), (u"@WIDTH@", u"%d" % (width + 44)),
                 (u"@EYEBROW@", esc(spaced(u"Poché  ·  " + eyebrow))), (u"@TITLE@", esc(title)),
                 (u"@MESSAGE@", esc(message or u"")), (u"@MSGVIS@", u"Visible" if message else u"Collapsed"),
                 (u"@FOOT@", esc(foot)), (u"@FOOTVIS@", u"Visible" if (buttons or links or foot) else u"Collapsed"),
                 (u"@ACCENT@", acc), (u"@BTN@", INK), (u"@BTNHOVER@", u"#2C3A4D")):
        x = x.replace(k, v)
    return x


class PocheWindow(forms.WPFWindow):
    """Base window. Subclasses wire their own controls, then call self.ShowDialog()."""

    def __init__(self, title, body, buttons=(), **kw):
        forms.WPFWindow.__init__(self, build_xaml(title, body, buttons, **kw), literal_string=True)
        if kw.get("scroll"):
            self._fit_screen()
        self.result = None
        self.close_b.Click += self._cancel
        self.drag_area.MouseLeftButtonDown += self._drag
        self.KeyDown += self._key

    def _fit_screen(self):
        """never higher than the screen, less the taskbar. In the same units as the window, so a scaled screen counts too."""
        try:
            from System.Windows import SystemParameters
            self.MaxHeight = min(900, max(320, SystemParameters.WorkArea.Height))
        except Exception:
            self.MaxHeight = 640

    def _drag(self, sender, args):
        try:
            self.DragMove()
        except Exception:
            pass

    def _cancel(self, sender=None, args=None):
        self.result = None
        self.Close()

    def accept(self):
        """Enter key; subclasses override."""
        pass

    def _key(self, sender, args):
        from System.Windows.Input import Key
        if args.Key == Key.Escape:
            args.Handled = True
            self._cancel()
        elif args.Key == Key.Enter:
            args.Handled = True
            self.accept()

    def done(self, result):
        self.result = result
        self.Close()


# ---- choose: option cards -----------------------------------------------------------
class _Choose(PocheWindow):
    def __init__(self, title, options, start=None, **kw):
        cards = []
        self.keys = []
        for i, o in enumerate(options):
            key, head, sub = (o, o, None) if not isinstance(o, (tuple, list)) else (list(o) + [None, None])[:3]
            self.keys.append(key)
            subx = (u'<TextBlock Text="%s" Foreground="#6B6F76" FontSize="12" TextWrapping="Wrap" Margin="0,3,0,0"/>'
                    % esc(sub)) if sub else u""
            cards.append(u'<Button x:Name="opt_%d" Tag="%d" Style="{StaticResource Card}"><StackPanel>'
                         u'<TextBlock Text="%s" FontSize="14" FontWeight="Medium" TextWrapping="Wrap"/>%s</StackPanel></Button>'
                         % (i, i, esc(head), subx))
        detail = kw.pop("detail", None)
        dx = (u'<Border Background="#FFFDF9" BorderBrush="#E6E0D7" BorderThickness="1" CornerRadius="8" Padding="12,9" '
              u'Margin="0,0,0,14"><TextBlock Text="%s" FontFamily="Cascadia Mono, Consolas" FontSize="11.5" '
              u'Foreground="#5D6168" TextWrapping="Wrap"/></Border>' % esc(detail)) if detail else u""
        body = u'<StackPanel>%s%s</StackPanel>' % (dx, u"".join(cards))
        PocheWindow.__init__(self, title, body, scroll=True, **kw)
        for i in range(len(options)):
            getattr(self, "opt_%d" % i).Click += self._pick
        if options:
            self.first = getattr(self, "opt_%d" % (self.keys.index(start) if start in self.keys else 0))
            self.first.Focus()
            self.Loaded += self._show_first

    def _show_first(self, sender, args):
        self.first.BringIntoView()

    def _pick(self, sender, args):
        self.done(self.keys[int(sender.Tag)])


def choose(title, options, message=None, detail=None, eyebrow=u"Print Sets", section="sheets", width=560, foot=u"", start=None):
    """options: ["text", ...] or [(key, title, subtitle), ...]. Returns key, or None if closed. start = the key to begin at."""
    w = _Choose(title, options, message=message, detail=detail, eyebrow=eyebrow, section=section, width=width,
                foot=foot, start=start)
    w.ShowDialog()
    return w.result


# ---- notice / confirm ---------------------------------------------------------------
class _Message(PocheWindow):
    def __init__(self, title, detail, buttons, **kw):
        body = (u'<Border Background="#FFFDF9" BorderBrush="#E6E0D7" BorderThickness="1" CornerRadius="8" Padding="12,9">'
                u'<TextBlock Text="%s" FontFamily="Cascadia Mono, Consolas" FontSize="11.5" Foreground="#5D6168" '
                u'TextWrapping="Wrap"/></Border>' % esc(detail)) if detail else u'<Border Height="0"/>'
        PocheWindow.__init__(self, title, body, buttons, scroll=True, **kw)
        self.ok_b.Click += lambda s, a: self.done(True)
        no = self.FindName("no_b")
        if no is not None:
            no.Click += lambda s, a: self.done(False)
        self.ok_b.Focus()

    def accept(self):
        self.done(True)


def notice(title, message=None, detail=None, ok=u"Done", eyebrow=u"Print Sets", section="sheets", width=520):
    _Message(title, detail, [(u"ok_b", ok, u"primary")], message=message, eyebrow=eyebrow,
             section=section, width=width).ShowDialog()


def confirm(title, message=None, yes=u"Yes", no=u"Cancel", danger=False, detail=None,
            eyebrow=u"Print Sets", section="sheets", width=520):
    w = _Message(title, detail, [(u"no_b", no, u"secondary"), (u"ok_b", yes, u"danger" if danger else u"primary")],
                 message=message, eyebrow=eyebrow, section=section, width=width)
    w.ShowDialog()
    return w.result is True


# ---- wait: something that runs outside Revit ---------------------------------------------
class _Wait(PocheWindow):
    """Revit keeps answering while this window is open, because nothing here waits: a timer only looks now and then."""
    def __init__(self, title, finished, limit, every, **kw):
        PocheWindow.__init__(self, title, u'<TextBlock x:Name="time_tb" Text="0 seconds" Foreground="#6B6F76"/>',
                             [(u"no_b", u"Stop", u"secondary")], **kw)
        from System import TimeSpan
        from System.Windows.Threading import DispatcherTimer
        self.finished, self.limit, self.looks, self.every = finished, limit, 0, every
        self.no_b.Click += self._cancel
        self.timer = DispatcherTimer()
        self.timer.Interval = TimeSpan.FromSeconds(every)
        self.timer.Tick += self._look

    def _look(self, sender=None, args=None):
        try:                                         # an error in a timer would reach Revit itself
            if self.result is not None:
                return
            self.looks += 1
            gone = self.looks * self.every
            if self.finished():
                self.done(u"finished")
            elif gone >= self.limit:
                self.done(u"too long")
            else:
                self.time_tb.Text = u"%d seconds" % gone
        except Exception as ex:
            self.done(u"%s" % ex or u"error")


def wait(title, finished, message=None, limit=120, every=0.5, eyebrow=u"Print Sets", section="sheets", width=520):
    """shows a window until finished() says True. u"finished", u"too long" after limit seconds, None when the person
    stopped it, or the words of an error."""
    w = _Wait(title, finished, limit, every, message=message, eyebrow=eyebrow, section=section, width=width)
    w.timer.Start()
    try:
        w.ShowDialog()
    finally:
        w.timer.Stop()
    return w.result


# ---- ask_text -----------------------------------------------------------------------
def chips_xaml(groups, prefix=u"chip"):
    """groups: [(label, [text, ...])] -> (xaml, [(name, text, group_index)])"""
    xs, names = [], []
    for gi, (label, items) in enumerate(groups):
        if not items:
            continue
        bt = []
        for ti, t in enumerate(items):
            n = u"%s_%d_%d" % (prefix, gi, ti)
            names.append((n, t, gi))
            bt.append(u'<Button x:Name="%s" Content="%s" Style="{StaticResource Chip}"/>' % (n, esc(t)))
        xs.append(u'<Grid Margin="0,10,0,0"><Grid.ColumnDefinitions><ColumnDefinition Width="64"/><ColumnDefinition Width="*"/>'
                  u'</Grid.ColumnDefinitions><TextBlock Text="%s" Foreground="#8A8E95" FontFamily="Jost, Segoe UI" FontSize="10.5" '
                  u'Margin="0,5,0,0"/><WrapPanel Grid.Column="1">%s</WrapPanel></Grid>' % (esc(spaced(label)), u"".join(bt)))
    return u"".join(xs), names


def system_chips(system):
    """Code and kind chips from a project's naming system (empty without one)."""
    if not system:
        return []
    kinds = [k.get(u"kind") for k in system.get(u"kinds", [])]
    d = system.get(u"default_kind")
    if d and d not in kinds:
        kinds.append(d)
    return [(u"Codes", [c.get(u"code") for c in system.get(u"codes", [])]), (u"Kinds", kinds)]


class _Ask(PocheWindow):
    def __init__(self, title, prompt, default, button, chips=None, **kw):
        cx, self.chip_names = chips_xaml(chips or [])
        hint = (u'<TextBlock Text="Pick from this project\'s naming system, or just type." Foreground="#8A8E95" '
                u'FontSize="12" Margin="0,8,0,0"/>') if self.chip_names else u""
        body = (u'<StackPanel><TextBlock Text="%s" Foreground="#1B2430" Margin="0,0,0,6"/>'
                u'<TextBox x:Name="text_tb" FontSize="14"/>%s%s</StackPanel>' % (esc(prompt), hint, cx))
        PocheWindow.__init__(self, title, body, [(u"no_b", u"Cancel", u"secondary"), (u"ok_b", button, u"primary")], **kw)
        self.text_tb.Text = default or u""
        self.no_b.Click += self._cancel
        self.ok_b.Click += lambda s, a: self.accept()
        for n, t, gi in self.chip_names:
            getattr(self, n).Click += self._chip
        self.text_tb.Focus()
        self.text_tb.SelectAll()

    def _chip(self, sender, args):
        """Insert the chip's text at the caret, with single spaces around it."""
        tb, t = self.text_tb, u"%s" % sender.Content
        i = tb.SelectionStart
        before, after = tb.Text[:i].rstrip(u" "), tb.Text[i + tb.SelectionLength:].lstrip(u" ")
        joined = (before + u" " if before else u"") + t
        tb.Text = joined + (u" " + after if after else u" ")
        tb.Focus()
        tb.SelectionStart = len(joined) + 1 if len(joined) < len(tb.Text) else len(tb.Text)
        tb.SelectionLength = 0

    def accept(self):
        self.done(self.text_tb.Text)


def ask_text(title, prompt, default=u"", button=u"OK", message=None, eyebrow=u"Print Sets", section="sheets",
             width=480, allow_empty=False, chips=None):
    """chips: [(group label, [texts])], e.g. system_chips(system): one click inserts, typing stays free."""
    w = _Ask(title, prompt, default, button, chips=chips, message=message, eyebrow=eyebrow, section=section,
             width=width)
    w.ShowDialog()
    if w.result is None:
        return None
    if not allow_empty and not w.result.strip():
        return None
    return w.result.strip() if not allow_empty else w.result


# ---- pick: searchable list ----------------------------------------------------------
ITEM_STYLE = u"""
<ListBox.ItemContainerStyle><Style TargetType="ListBoxItem">
  <Setter Property="FocusVisualStyle" Value="{x:Null}"/><Setter Property="Cursor" Value="Hand"/>
  <Setter Property="HorizontalContentAlignment" Value="Stretch"/><Setter Property="Foreground" Value="#1B2430"/>
  <Setter Property="Template"><Setter.Value><ControlTemplate TargetType="ListBoxItem">
    <Border x:Name="bd" Background="Transparent" CornerRadius="7" Padding="0,7,12,7" Margin="0,0,4,1">
      <Grid><Grid.ColumnDefinitions><ColumnDefinition Width="Auto"/><ColumnDefinition Width="Auto"/><ColumnDefinition Width="*"/></Grid.ColumnDefinitions>
        <Rectangle x:Name="bar" Width="3" Margin="0,0,11,0" Fill="Transparent"/>
        <Border x:Name="ck" Grid.Column="1" Width="15" Height="15" CornerRadius="3" BorderBrush="#BDB6AA" BorderThickness="1.2"
                Background="#FFFFFF" Margin="0,0,12,0" VerticalAlignment="Center" Visibility="@CHECKVIS@">
          <Path x:Name="tk" Data="M2.5,7 L5.8,10 L11.5,3.5" Stroke="#FFFFFF" StrokeThickness="1.8" Visibility="Hidden"/></Border>
        <ContentPresenter Grid.Column="2" VerticalAlignment="Center"/></Grid></Border>
    <ControlTemplate.Triggers>
      <Trigger Property="IsMouseOver" Value="True"><Setter TargetName="bd" Property="Background" Value="#EFEBE4"/></Trigger>
      <Trigger Property="IsSelected" Value="True"><Setter TargetName="bd" Property="Background" Value="#F3ECE3"/>
        <Setter TargetName="bar" Property="Fill" Value="@ACCENT@"/><Setter TargetName="ck" Property="Background" Value="@ACCENT@"/>
        <Setter TargetName="ck" Property="BorderBrush" Value="@ACCENT@"/><Setter TargetName="tk" Property="Visibility" Value="Visible"/></Trigger>
    </ControlTemplate.Triggers></ControlTemplate></Setter.Value></Setter>
</Style></ListBox.ItemContainerStyle>"""


class _Pick(PocheWindow):
    def __init__(self, rows, title, multiselect, button, noun, lead_width, preselect, no=u"Cancel", **kw):
        self.multi = multiselect
        self.noun = noun
        self.keys, self.texts, items = [], [], []
        for i, r in enumerate(rows):
            if not isinstance(r, (tuple, list)):
                r = (r, None, r, None)
            key, lead, main, trail = (list(r) + [None] * 4)[:4]
            self.keys.append(key)
            self.texts.append(u" ".join(u"%s" % x for x in (lead, main, trail) if x).lower())
            items.append(
                u'<ListBoxItem Tag="%d"><Grid><Grid.ColumnDefinitions><ColumnDefinition Width="%s"/>'
                u'<ColumnDefinition Width="*"/><ColumnDefinition Width="Auto"/></Grid.ColumnDefinitions>'
                u'<TextBlock Text="%s" Foreground="#8A8E95" Typography.NumeralAlignment="Tabular"/>'
                u'<TextBlock Grid.Column="1" Text="%s" Foreground="#1B2430" TextTrimming="CharacterEllipsis"/>'
                u'<TextBlock Grid.Column="2" Text="%s" Foreground="#8A8E95" FontSize="12" Margin="14,0,0,0" '
                u'Typography.NumeralAlignment="Tabular"/></Grid></ListBoxItem>'
                % (i, (u"%d" % lead_width) if lead is not None else u"0", esc(lead), esc(main), esc(trail)))
        acc = _accent(kw.get("section", "sheets"))
        body = (u'<StackPanel>'
                u'<Grid Margin="0,0,0,12"><TextBox x:Name="search_tb" Padding="24,0,0,0"/>'
                u'<Path Data="M0,0 A4.5,4.5 0 1 1 0.01,0 M7.2,3.4 L10.5,6.7" Stroke="#8A8E95" StrokeThickness="1.4" '
                u'Margin="13,0,0,0" VerticalAlignment="Center" HorizontalAlignment="Left" IsHitTestVisible="False" '
                u'RenderTransform="1,0,0,1,0,-1"/>'
                u'<TextBlock x:Name="hint_tb" Text="Search" Foreground="#A4A7AC" Margin="35,0,0,0" '
                u'VerticalAlignment="Center" IsHitTestVisible="False"/></Grid>'
                u'<Border Background="#FFFDF9" BorderBrush="#E6E0D7" BorderThickness="1" CornerRadius="10" Padding="6">'
                u'<ListBox x:Name="list_lb" BorderThickness="0" Background="Transparent" MaxHeight="400" HorizontalContentAlignment="Stretch" '
                u'SelectionMode="%s" ScrollViewer.HorizontalScrollBarVisibility="Disabled" '
                u'VirtualizingStackPanel.IsVirtualizing="False">'
                u'<ListBox.Resources><Style TargetType="ScrollBar" BasedOn="{StaticResource Thin}"/></ListBox.Resources>'
                u'%s%s</ListBox></Border></StackPanel>'
                % (u"Multiple" if multiselect else u"Single",
                   ITEM_STYLE.replace(u"@CHECKVIS@", u"Visible" if multiselect else u"Collapsed").replace(u"@ACCENT@", acc),
                   u"".join(items)))
        links = (u'<Button x:Name="all_b" Content="Select all" Style="{StaticResource Link}"/>'
                 u'<Button x:Name="none_b" Content="None" Style="{StaticResource Link}"/>') if multiselect else u""
        PocheWindow.__init__(self, title, body, [(u"no_b", no, u"secondary"), (u"ok_b", button, u"primary")],
                             links=links, **kw)
        self.items = list(self.list_lb.Items)
        self.no_b.Click += self._cancel
        self.ok_b.Click += lambda s, a: self.accept()
        self.search_tb.TextChanged += self._filter
        self.search_tb.PreviewKeyDown += self._search_key
        self.list_lb.SelectionChanged += self._count
        if multiselect:
            self.all_b.Click += lambda s, a: self._select(True)
            self.none_b.Click += lambda s, a: self._select(False)
            for it in self.items:
                if preselect and self.keys[int(it.Tag)] in preselect:
                    it.IsSelected = True
        else:
            self.list_lb.MouseDoubleClick += lambda s, a: self.accept()
            if self.items:
                self.list_lb.SelectedIndex = 0
        self._count()
        self.search_tb.Focus()

    def _visible(self):
        from System.Windows import Visibility
        return [it for it in self.items if it.Visibility == Visibility.Visible]

    def _filter(self, sender, args):
        from System.Windows import Visibility
        q = self.search_tb.Text.strip().lower()
        self.hint_tb.Visibility = Visibility.Collapsed if q else Visibility.Visible
        words = q.split()
        for it in self.items:
            t = self.texts[int(it.Tag)]
            it.Visibility = Visibility.Visible if all(w in t for w in words) else Visibility.Collapsed
        vis = self._visible()
        if not self.multi:
            sel = self.list_lb.SelectedItem
            if not vis:
                self.list_lb.SelectedItem = None
            elif sel is None or sel not in vis:
                self.list_lb.SelectedItem = vis[0]
            if self.list_lb.SelectedItem is not None:
                self.list_lb.ScrollIntoView(self.list_lb.SelectedItem)
        self._count()

    def _search_key(self, sender, args):
        from System.Windows.Input import Key
        vis = self._visible()
        if not vis or self.multi or args.Key not in (Key.Down, Key.Up):
            return
        args.Handled = True
        sel = self.list_lb.SelectedItem
        i = vis.index(sel) if sel in vis else -1
        i = min(len(vis) - 1, i + 1) if args.Key == Key.Down else max(0, i - 1)
        self.list_lb.SelectedItem = vis[i]
        self.list_lb.ScrollIntoView(vis[i])

    def _select(self, on):
        for it in self._visible():
            it.IsSelected = on

    def _count(self, sender=None, args=None):
        n, v = len(self.items), len(self._visible())
        if self.multi:
            s = self.list_lb.SelectedItems.Count
            self.foot_tb.Text = u"%d selected" % s + (u"  ·  showing %d of %d" % (v, n) if v != n else u"")
            self.ok_b.IsEnabled = s > 0
        else:
            self.foot_tb.Text = u"%d %s" % (n, self.noun) if v == n else u"%d of %d %s" % (v, n, self.noun)
            self.ok_b.IsEnabled = self.list_lb.SelectedItem is not None

    def accept(self):
        if self.multi:
            picked = [self.keys[int(it.Tag)] for it in self.items if it.IsSelected]
            if picked:
                self.done(picked)
        elif self.list_lb.SelectedItem is not None and self.list_lb.SelectedItem in self._visible():
            self.done(self.keys[int(self.list_lb.SelectedItem.Tag)])


def pick(rows, title, message=None, multiselect=False, button=u"Use", noun=u"items", lead_width=48,
         preselect=None, eyebrow=u"Print Sets", section="sheets", width=620, no=u"Cancel"):
    """rows: ["text", ...] or [(key, lead, main, trail), ...] (lead/trail may be None).
    Returns key (single), [keys] (multi), or None if closed."""
    w = _Pick(rows, title, multiselect, button, noun, lead_width, preselect, no=no,
              message=message, eyebrow=eyebrow, section=section, width=width)
    w.ShowDialog()
    return w.result


# ---- fill_in: a table with one text box per row --------------------------------------
class _Fill(PocheWindow):
    """rows: [(key, label, sub, default)]. One text box per row; a grey line under it shows
    what the text makes (example(key, text) -> preview text)."""

    def __init__(self, rows, title, button, column, example, first=u"Sheet collection", **kw):
        self.keys, self.example = [], example
        rx = []
        for i, r in enumerate(rows):
            key, label, sub, default = (list(r) + [None] * 4)[:4]
            self.keys.append((key, default or u""))
            rx.append(
                u'<Grid Margin="0,0,0,2"><Grid.ColumnDefinitions><ColumnDefinition Width="*"/>'
                u'<ColumnDefinition Width="170"/></Grid.ColumnDefinitions>'
                u'<StackPanel Margin="0,4,14,8"><TextBlock Text="%s" FontSize="14" Foreground="#1B2430" '
                u'TextTrimming="CharacterEllipsis"/><TextBlock Text="%s" FontSize="12" Foreground="#8A8E95" '
                u'Margin="0,2,0,0"/><TextBlock x:Name="ex_%d" FontSize="12" Foreground="#5D6168" '
                u'TextTrimming="CharacterEllipsis" Margin="0,3,0,0"/></StackPanel>'
                u'<TextBox x:Name="in_%d" Grid.Column="1" FontSize="14" VerticalAlignment="Top" Margin="0,4,0,0"/>'
                u'</Grid>' % (esc(label), esc(sub or u""), i, i))
        head = (u'<Grid Margin="0,0,0,8"><Grid.ColumnDefinitions><ColumnDefinition Width="*"/>'
                u'<ColumnDefinition Width="170"/></Grid.ColumnDefinitions>'
                u'<TextBlock Text="%s" Foreground="#8A8E95" FontFamily="Jost, Segoe UI" FontSize="10.5"/>'
                u'<TextBlock Grid.Column="1" Text="%s" Foreground="#8A8E95" FontFamily="Jost, Segoe UI" '
                u'FontSize="10.5"/></Grid>' % (esc(spaced(first)), esc(spaced(column))))
        body = (u'<StackPanel>%s<Border Background="#FFFDF9" BorderBrush="#E6E0D7" BorderThickness="1" '
                u'CornerRadius="10" Padding="16,10"><ScrollViewer MaxHeight="420" VerticalScrollBarVisibility="Auto">'
                u'<ScrollViewer.Resources><Style TargetType="ScrollBar" BasedOn="{StaticResource Thin}"/>'
                u'</ScrollViewer.Resources><StackPanel>%s</StackPanel></ScrollViewer></Border></StackPanel>'
                % (head, u"".join(rx)))
        PocheWindow.__init__(self, title, body, [(u"no_b", u"Cancel", u"secondary"), (u"ok_b", button, u"primary")],
                             **kw)
        self.no_b.Click += self._cancel
        self.ok_b.Click += lambda s, a: self.accept()
        for i, (key, default) in enumerate(self.keys):
            tb = getattr(self, "in_%d" % i)
            tb.TextChanged += self._changed
            tb.Text = default
            self._show(i)
        if self.keys:
            self.in_0.Focus()

    def _changed(self, sender, args):
        for i in range(len(self.keys)):
            if getattr(self, "in_%d" % i) is sender:
                self._show(i)

    def _show(self, i):
        t = getattr(self, "in_%d" % i).Text
        if self.example is not None:
            getattr(self, "ex_%d" % i).Text = self.example(self.keys[i][0], t.strip())

    def values(self):
        return dict((k, getattr(self, "in_%d" % i).Text.strip()) for i, (k, _d) in enumerate(self.keys))

    def accept(self):
        self.done(self.values())


def fill_in(rows, title, message=None, button=u"Next", column=u"Prefix", example=None,
            eyebrow=u"Sheets", section="sheets", width=640, first=u"Sheet collection"):
    """rows: [(key, label, sub, default)]. first, column: the two headings. Returns {key: text} (stripped), or None if closed."""
    w = _Fill(rows, title, button, column, example, first=first, message=message, eyebrow=eyebrow, section=section,
              width=width)
    w.ShowDialog()
    return w.result
