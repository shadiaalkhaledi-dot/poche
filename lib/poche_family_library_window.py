# -*- coding: utf-8 -*-
"""The Family Library window: a picture of every family in groups, and what is known about the one you pick on the right.

It only shows what lib/poche_family_library.py worked out. It loads nothing and changes nothing.

    show(rows, kind) -> (OPEN, path) | (FOLDER, None) | (WALLS, None) | (None, None)
"""
import poche_dialogs as D
import poche_family_library as L

OPEN, FOLDER, WALLS = u"open", u"folder", u"walls"
FACTS, STEPS, MARK = 4, 3, u"#C9C4BB"
DOTS = {L.OK: u"#9FB8A3", L.LOOK: u"#E0960F", L.STOP: u"#1B2430"}
SMALL = u'FontSize="11.5" Foreground="#5D6168" TextWrapping="Wrap"'
LOOK = u"""
<Style x:Key="Tile" TargetType="Button">
  <Setter Property="Cursor" Value="Hand"/><Setter Property="FocusVisualStyle" Value="{x:Null}"/><Setter Property="Width" Value="172"/>
  <Setter Property="Margin" Value="0,0,11,11"/><Setter Property="HorizontalContentAlignment" Value="Stretch"/>
  <Setter Property="Template"><Setter.Value><ControlTemplate TargetType="Button">
    <Border x:Name="b" Background="#FFFDF9" BorderBrush="#E6E0D7" BorderThickness="1.5" CornerRadius="10" Padding="1"><ContentPresenter/></Border>
    <ControlTemplate.Triggers>
      <Trigger Property="IsMouseOver" Value="True"><Setter TargetName="b" Property="BorderBrush" Value="#BDB6AA"/></Trigger>
      <Trigger Property="IsKeyboardFocused" Value="True"><Setter TargetName="b" Property="BorderBrush" Value="@ACCENT@"/></Trigger>
      <Trigger Property="Tag" Value="on"><Setter TargetName="b" Property="BorderBrush" Value="@ACCENT@"/></Trigger>
    </ControlTemplate.Triggers></ControlTemplate></Setter.Value></Setter>
</Style>
<Style x:Key="Tab" TargetType="Button">
  <Setter Property="Cursor" Value="Hand"/><Setter Property="FocusVisualStyle" Value="{x:Null}"/><Setter Property="Margin" Value="0,0,24,0"/>
  <Setter Property="Template"><Setter.Value><ControlTemplate TargetType="Button">
    <Border x:Name="b" Background="Transparent" BorderBrush="Transparent" BorderThickness="0,0,0,2.5" Padding="0,0,0,7">
      <TextBlock x:Name="t" Text="{TemplateBinding Content}" FontFamily="Jost, Segoe UI" FontSize="15" FontWeight="Medium" Foreground="#6B6F76"/></Border>
    <ControlTemplate.Triggers>
      <Trigger Property="IsMouseOver" Value="True"><Setter TargetName="t" Property="Foreground" Value="#1B2430"/></Trigger>
      <Trigger Property="IsKeyboardFocused" Value="True"><Setter TargetName="t" Property="Foreground" Value="@ACCENT@"/></Trigger>
      <Trigger Property="Tag" Value="on"><Setter TargetName="b" Property="BorderBrush" Value="@ACCENT@"/><Setter TargetName="t" Property="Foreground" Value="#1B2430"/></Trigger>
    </ControlTemplate.Triggers></ControlTemplate></Setter.Value></Setter>
</Style>
<Style TargetType="ScrollBar" BasedOn="{StaticResource Thin}"/>
"""


def words(text, kind):
    return text % (kind or u"project") if u"%s" in text else text


def plain(text):
    """a name for the window's own language, where a text that starts with { would be read as an order."""
    return (u"{}" if text.startswith(u"{") else u"") + D.esc(text)


def tabs(on, families=None, walls=None):
    """the two halves of the library, above the search. A half that was not read yet has no number."""
    return u'<Border BorderBrush="#E2DCD2" BorderThickness="0,0,0,1" Margin="0,0,0,12"><StackPanel Orientation="Horizontal">%s</StackPanel></Border>' % u"".join(
        u'<Button x:Name="tab_%s" Content="%s" Style="{StaticResource Tab}"%s/>' % (n, label if many is None else u"%s %d" % (label, many), u' Tag="on"' if n == on else u"")
        for n, label, many in ((u"families", u"Families", families), (u"walls", u"Walls", walls)))


def tile(i, r, kind):
    return (u'<Button x:Name="tile_%d" Style="{StaticResource Tile}" ToolTip="%s"><StackPanel>'
            u'<Border Background="#FFFFFF" CornerRadius="8,8,0,0" Height="112" BorderBrush="#F0EBE3" BorderThickness="0,0,0,1"><Grid>'
            u'<TextBlock x:Name="empty_%d" Text="No picture" FontSize="11.5" Foreground="#8A8E95" HorizontalAlignment="Center" VerticalAlignment="Center"/>'
            u'<Image x:Name="pic_%d" Stretch="Uniform" Margin="4" RenderOptions.BitmapScalingMode="HighQuality"/></Grid></Border>'
            u'<StackPanel Margin="10,8,8,10"><TextBlock Text="%s" FontSize="12" TextWrapping="Wrap" Height="34" TextTrimming="CharacterEllipsis"/>'
            u'<TextBlock Text="%s" %s Margin="0,4,0,3"/><StackPanel Orientation="Horizontal"><Ellipse Width="7" Height="7" Fill="%s" Margin="0,1,7,0"/>'
            u'<TextBlock Text="%s" FontSize="11.5"/></StackPanel></StackPanel></StackPanel></Button>'
            % (i, plain(r.name), i, i, plain(r.name), u"Version %d" % r.version if r.version is not None else u"No version", SMALL,
               DOTS.get(r.mark, MARK), D.esc(words(r.state, kind))))


def groups(rows):
    """[(title, [index of a row])], in the order of the rows."""
    out = []
    for i, r in enumerate(rows):
        if not out or out[-1][0] != r.group:
            out.append((r.group, []))
        out[-1][1].append(i)
    return out


def body(rows, kind, height, walls=None):
    chips = u"".join(u'<Button x:Name="%s_b" Style="{StaticResource Chip}"/>' % n for n in (u"all", u"here", u"older", u"unsaved"))
    lists = u"".join(
        u'<StackPanel x:Name="group_%d"><Grid Margin="0,4,14,8"><TextBlock Text="%s" FontFamily="Jost, Segoe UI" FontSize="12" FontWeight="Medium" Foreground="#6B6F76"/>'
        u'<Button x:Name="more_%d" Style="{StaticResource Link}" HorizontalAlignment="Right" Margin="0"/></Grid><WrapPanel>%s</WrapPanel></StackPanel>'
        % (g, D.esc(D.spaced(title)), g, u"".join(tile(i, rows[i], kind) for i in some)) for g, (title, some) in enumerate(groups(rows)))
    facts = u"".join(
        u'<Border x:Name="fact_%d" BorderBrush="#F0EBE3" BorderThickness="0,1,0,0" Padding="0,7"><Grid><Grid.ColumnDefinitions><ColumnDefinition Width="98"/>'
        u'<ColumnDefinition Width="Auto"/><ColumnDefinition Width="*"/></Grid.ColumnDefinitions><TextBlock x:Name="fact_l_%d" Foreground="#6B6F76" FontSize="12"/>'
        u'<TextBlock x:Name="fact_d_%d" Grid.Column="1" Text="&#x25CF;" FontSize="9" Margin="0,3,7,0"/>'
        u'<TextBlock x:Name="fact_t_%d" Grid.Column="2" FontSize="12.5" TextWrapping="Wrap"/></Grid></Border>' % (i, i, i, i) for i in range(FACTS))
    todo = u"".join(u'<TextBlock x:Name="step_%d" FontSize="12.5" TextWrapping="Wrap" Margin="0,5,0,0"/>' % i for i in range(STEPS))
    return (
        u'<Grid Height="%d"><Grid.Resources>%s</Grid.Resources><Grid.RowDefinitions><RowDefinition Height="Auto"/><RowDefinition Height="Auto"/><RowDefinition Height="*"/></Grid.RowDefinitions>%s'
        u'<Grid Grid.Row="1" Margin="0,0,0,8"><Grid.ColumnDefinitions><ColumnDefinition Width="240"/><ColumnDefinition Width="*"/></Grid.ColumnDefinitions>'
        u'<TextBox x:Name="search_tb" VerticalAlignment="Center"/><TextBlock x:Name="hint_tb" Text="Search a name" Foreground="#A4A7AC" Margin="13,0,0,0" '
        u'VerticalAlignment="Center" IsHitTestVisible="False"/><WrapPanel Grid.Column="1" Margin="14,6,0,0">%s</WrapPanel></Grid>'
        u'<Grid Grid.Row="2"><Grid.ColumnDefinitions><ColumnDefinition Width="*"/><ColumnDefinition Width="326"/></Grid.ColumnDefinitions>'
        u'<ScrollViewer VerticalScrollBarVisibility="Auto" Margin="0,0,14,0"><StackPanel>%s<TextBlock x:Name="none_tb" Foreground="#5D6168" TextWrapping="Wrap" Margin="2,10,20,0"/>'
        u'</StackPanel></ScrollViewer>'
        u'<Border Grid.Column="1" Background="#FFFDF9" BorderBrush="#E6E0D7" BorderThickness="1" CornerRadius="12" VerticalAlignment="Top"><Grid MaxHeight="%d">'
        u'<TextBlock x:Name="pick_tb" Text="Pick a family to see more." Foreground="#5D6168" Margin="18"/><ScrollViewer x:Name="side_g" VerticalScrollBarVisibility="Auto"><StackPanel>'
        u'<Border Background="#FFFFFF" CornerRadius="12,12,0,0" Height="150" BorderBrush="#F0EBE3" BorderThickness="0,0,0,1">'
        u'<Image x:Name="big_im" Stretch="Uniform" Margin="8" RenderOptions.BitmapScalingMode="HighQuality"/></Border>'
        u'<StackPanel Margin="18,13,18,16"><TextBlock x:Name="name_tb" FontFamily="Jost, Segoe UI" FontSize="17" FontWeight="Medium" TextWrapping="Wrap" Margin="0,0,0,8"/>%s'
        u'<Border x:Name="do_g" BorderBrush="#E0960F" BorderThickness="3,0,0,0" Padding="12,1,0,1" Margin="0,8,0,0"><StackPanel>'
        u'<TextBlock x:Name="do_tb" FontWeight="Medium" TextWrapping="Wrap"/>%s</StackPanel></Border>'
        u'<TextBlock x:Name="path_tb" FontSize="11.5" Foreground="#8A8E95" TextWrapping="Wrap" Margin="0,12,0,0"/></StackPanel></StackPanel></ScrollViewer></Grid></Border></Grid></Grid>'
        % (height, LOOK, tabs(u"families", len(rows), walls), chips, lists, height - 104, facts, todo))


def _room():
    try:
        from System.Windows import SystemParameters
        area = SystemParameters.WorkArea
        return int(min(1130, area.Width - 60)), int(max(360, min(640, area.Height - 290)))
    except Exception:
        return 1130, 560


def _see(control, yes):
    from System.Windows import Visibility
    control.Visibility = Visibility.Visible if yes else Visibility.Collapsed


def image(png):
    """a picture for the screen from the bytes of a PNG, or None. A picture that can't be read never stops the window."""
    if not png:
        return None
    try:
        from System import Array, Byte
        from System.IO import MemoryStream
        from System.Windows.Media.Imaging import BitmapCacheOption, BitmapImage
        im = BitmapImage()
        im.BeginInit()
        im.CacheOption = BitmapCacheOption.OnLoad
        im.StreamSource = MemoryStream(Array[Byte](bytearray(png)))
        im.EndInit()
        return im
    except Exception:
        return None


def brush(colour):
    from System.Windows.Media import BrushConverter
    return BrushConverter().ConvertFromString(colour)


class _Library(D.PocheWindow):
    def __init__(self, rows, kind, walls=None):
        self.rows, self.kind, self.what, self.open, self.unfolded = rows, kind, L.ALL, None, set()
        width, height = _room()
        D.PocheWindow.__init__(self, u"Your library", body(rows, kind, height, walls),
                               [(u"copy_b", u"Copy name", u"secondary"), (u"open_b", u"Open folder", u"primary")],
                               message=L.top(rows, kind), eyebrow=u"Library", section="families", width=width,
                               links=u'<Button x:Name="folder_b" Content="Add a folder" Style="{StaticResource Link}"/>',
                               foot=u"This window only looks. It never loads a family or changes the model.")
        self.groups = groups(rows)
        self.pictures = [image(r.picture()) for r in rows]
        for i, r in enumerate(rows):
            if self.pictures[i] is not None:
                getattr(self, "pic_%d" % i).Source = self.pictures[i]
                _see(getattr(self, "empty_%d" % i), False)
            getattr(self, "tile_%d" % i).Click += self._pick(i)
        for g in range(len(self.groups)):
            getattr(self, "more_%d" % g).Click += self._unfold(g)
        for button, what in self._chips():
            button.Click += self._show(what)
        self.search_tb.TextChanged += lambda s, a: self.refresh()
        self.copy_b.Click += self._copy
        self.open_b.Click += lambda s, a: self._leave()
        self.tab_walls.Click += lambda s, a: self.done((WALLS, None))
        self.folder_b.Click += lambda s, a: self.done((FOLDER, None))
        self.refresh()
        first = [i for i, r in enumerate(rows) if not r.small]
        older = [i for i in first if rows[i].here in (u"older", u"other")]
        self.pick((older + first + [None])[0])
        self.search_tb.Focus()

    def _chips(self):
        return ((self.all_b, L.ALL), (self.here_b, L.HERE), (self.older_b, L.OLDER), (self.unsaved_b, L.UNSAVED))

    def refresh(self):
        """what the filter and the search leave. Small parts are folded away until someone asks, or searches."""
        text = self.search_tb.Text or u""
        _see(self.hint_tb, not text)
        kept = L.shown(self.rows, self.what, text)
        names = {L.ALL: u"All", L.HERE: u"In this %s" % self.kind, L.OLDER: u"Older here", L.UNSAVED: u"File missing"}
        for button, what in self._chips():
            button.Content = u"%s %d" % (names[what], len(L.shown(self.rows, what)))
            button.Tag = u"on" if what == self.what else u""
            _see(button, bool(self.kind) or what not in (L.HERE, L.OLDER))
        for g, (_, some) in enumerate(self.groups):
            fits = [i for i in some if self.rows[i] in kept]
            small = [i for i in fits if self.rows[i].small]
            fold = self.what == L.ALL and not text and len(small) < len(fits) and g not in self.unfolded
            for i in some:
                _see(getattr(self, "tile_%d" % i), i in fits and not (fold and i in small))
            more = getattr(self, "more_%d" % g)
            _see(more, bool(small) and self.what == L.ALL and not text and len(small) < len(fits))
            more.Content = u"Show %s" % L.many(len(small), u"small part") if fold else u"Hide the small parts"
            _see(getattr(self, "group_%d" % g), bool(fits))
        self.none_tb.Text = u"" if kept else u"Nothing fits. Try another word or another button above." if self.rows else (
            u"No families found. If yours are in another folder, click Add a folder.")

    def pick(self, i):
        self.open = i
        for n in range(len(self.rows)):
            getattr(self, "tile_%d" % n).Tag = u"on" if n == i else u""
        _see(self.side_g, i is not None)
        _see(self.pick_tb, i is None)
        r = self.rows[i] if i is not None else None
        self.copy_b.IsEnabled = r is not None
        self.open_b.IsEnabled = r is not None and r.file is not None
        if r is None:
            return
        self.big_im.Source = self.pictures[i]
        self.name_tb.Text = r.name
        facts = L.facts(r, self.kind)
        for n in range(FACTS):
            fact = facts[n] if n < len(facts) else None
            _see(getattr(self, "fact_%d" % n), fact is not None)
            if fact:
                label, mark, text = fact
                getattr(self, "fact_l_%d" % n).Text, getattr(self, "fact_t_%d" % n).Text = label, text
                dot = getattr(self, "fact_d_%d" % n)
                _see(dot, mark is not None)
                dot.Foreground = brush(DOTS.get(mark, MARK))
        todo = L.steps(r, self.kind)
        _see(self.do_g, todo is not None)
        if todo:
            self.do_tb.Text = todo[0]
            for n in range(STEPS):
                one = todo[1][n] if n < len(todo[1]) else None
                _see(getattr(self, "step_%d" % n), one is not None)
                getattr(self, "step_%d" % n).Text = u"" if one is None else one if len(todo[1]) == 1 else u"%d.  %s" % (n + 1, one)
        self.path_tb.Text = u"" if not r.file else r.file["path"] + (
            u"\nAlso in %s." % L.many(len(r.files) - 1, u"other folder") if len(r.files) > 1 else u"")

    def _pick(self, i):
        return lambda s, a: self.pick(i)

    def _show(self, what):
        def click(sender, args):
            self.what = what
            self.refresh()
        return click

    def _unfold(self, g):
        def click(sender, args):
            self.unfolded ^= set([g])
            self.refresh()
        return click

    def _copy(self, sender, args):
        try:                                         # another program can hold the clipboard
            from System.Windows import Clipboard
            Clipboard.SetText(self.rows[self.open].name)
            self.foot_tb.Text = u"The name is copied."
        except Exception:
            self.foot_tb.Text = u"Another program was using the clipboard. Click Copy name again."

    def _leave(self):
        """closes first: this window stays on top of everything, so a folder would open behind it."""
        r = self.rows[self.open] if self.open is not None else None
        if r is not None and r.file:
            self.done((OPEN, r.file["path"]))


def show(rows, kind, walls=None):
    """walls = how many wall types the other tab has, when it was read already"""
    w = _Library(rows, kind, walls)
    w.ShowDialog()
    return w.result or (None, None)
