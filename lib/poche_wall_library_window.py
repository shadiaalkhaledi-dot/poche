# -*- coding: utf-8 -*-
"""The Walls tab of the library: every wall type drawn to one scale, in groups, and all that is known about the one you pick.

It only shows what lib/poche_wall_library.py worked out. It changes nothing: it gives back what was ticked.

It has two views: All walls, and Help me choose for someone who doesn't know the marks (lib/poche_wall_marks.py has its words).

    show(rows, project) -> (BRING, [Row]) | (ONE, [Row]) from Help me choose | (MAKE, [Row]) for the gaps there | (FAMILIES, None) | (PHASE, None) | (None, None)
"""
import poche_dialogs as D
import poche_family_library_window as F
import poche_wall_library as L
import poche_wall_marks as M
import poche_wall_new as N

BRING, ONE, MAKE, FAMILIES, PHASE = u"bring", u"one", u"make", u"families", u"phase"
SCALE, WIDE, HIGH = 0.4, 144, 112                   # pixels for a millimetre on a tile, and the room there
MARK, ACCENT = u"#C9C4BB", D._accent("families")
DOTS = {L.OK: u"#9FB8A3", L.LOOK: u"#E0960F"}
NS = u'xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation"'
TICK = u"""
<Style x:Key="Tick" TargetType="Button">
  <Setter Property="Cursor" Value="Hand"/><Setter Property="FocusVisualStyle" Value="{x:Null}"/>
  <Setter Property="Template"><Setter.Value><ControlTemplate TargetType="Button">
    <Border Background="Transparent" Padding="6"><Border x:Name="b" Width="18" Height="18" CornerRadius="5" Background="#FFFFFF" BorderBrush="#BDB6AA" BorderThickness="1.4">
      <Path x:Name="p" Data="M3,7.5 L6.3,10.8 L12,4.5" Stroke="#FFFFFF" StrokeThickness="1.8" Visibility="Hidden"/></Border></Border>
    <ControlTemplate.Triggers>
      <Trigger Property="IsMouseOver" Value="True"><Setter TargetName="b" Property="BorderBrush" Value="@ACCENT@"/></Trigger>
      <Trigger Property="IsKeyboardFocused" Value="True"><Setter TargetName="b" Property="BorderBrush" Value="@ACCENT@"/></Trigger>
      <Trigger Property="Tag" Value="on"><Setter TargetName="b" Property="Background" Value="@ACCENT@"/>
        <Setter TargetName="b" Property="BorderBrush" Value="@ACCENT@"/><Setter TargetName="p" Property="Visibility" Value="Visible"/></Trigger>
    </ControlTemplate.Triggers></ControlTemplate></Setter.Value></Setter>
</Style>
<Style x:Key="Way" TargetType="Button">
  <Setter Property="Cursor" Value="Hand"/><Setter Property="FocusVisualStyle" Value="{x:Null}"/><Setter Property="Foreground" Value="#1B2430"/>
  <Setter Property="HorizontalAlignment" Value="Left"/><Setter Property="Margin" Value="0,0,0,4"/>
  <Setter Property="Template"><Setter.Value><ControlTemplate TargetType="Button">
    <Border x:Name="b" Background="#EFEBE4" BorderBrush="#EFEBE4" BorderThickness="1" CornerRadius="4" Padding="6,1,6,2"><ContentPresenter/></Border>
    <ControlTemplate.Triggers>
      <Trigger Property="IsMouseOver" Value="True"><Setter TargetName="b" Property="BorderBrush" Value="@ACCENT@"/></Trigger>
      <Trigger Property="IsKeyboardFocused" Value="True"><Setter TargetName="b" Property="BorderBrush" Value="@ACCENT@"/></Trigger>
      <Trigger Property="Tag" Value="on"><Setter TargetName="b" Property="Background" Value="@ACCENT@"/><Setter Property="Foreground" Value="#FFFFFF"/></Trigger>
    </ControlTemplate.Triggers></ControlTemplate></Setter.Value></Setter>
</Style>
<Style x:Key="Picture" TargetType="Button">
  <Setter Property="Cursor" Value="Hand"/><Setter Property="FocusVisualStyle" Value="{x:Null}"/><Setter Property="IsTabStop" Value="False"/>
  <Setter Property="HorizontalContentAlignment" Value="Stretch"/>
  <Setter Property="Template"><Setter.Value><ControlTemplate TargetType="Button"><Border Background="Transparent"><ContentPresenter/></Border></ControlTemplate></Setter.Value></Setter>
</Style>"""
say = F.plain


def text(words, size=12.5, colour=u"#1B2430", more=u""):
    return u'<TextBlock Text="%s" FontSize="%s" Foreground="%s" TextWrapping="Wrap" %s/>' % (say(words), size, colour, more)


def small(words, more=u""):
    return text(words, 11.5, u"#5D6168", more)


def dot(mark, more=u""):
    return u'<Ellipse Width="7" Height="7" Fill="%s" HorizontalAlignment="Left" VerticalAlignment="Top" %s/>' % (DOTS.get(mark, MARK), more)


def canvas(t, wide, high, top, bottom, most, room, named=False):
    s = L.scale(t, room, most)
    width = (t.get("width") or 0) * s
    left = (wide - width) / 2.0
    shapes, bands = L.drawing(t, left, top, bottom, s)
    out = [u'<Path Data="%s"%s%s StrokeThickness="%s"/>' % (path, u' Fill="%s"' % fill if fill else u"", u' Stroke="%s"' % line if line else u"", thick)
           for path, fill, line, thick in shapes if path]
    if named:
        middle = u'<TextBlock Text="%s" FontSize="%s" Foreground="%s" Width="60" TextAlignment="Center" Canvas.Left="%.1f" Canvas.Top="%.1f"/>'
        out.append(u'<Path Data="M%.1f,20 H%.1f M%.1f,16 V24 M%.1f,16 V24" Stroke="#1B2430" StrokeThickness="0.9"/>' % (left, left + width, left, left + width))
        out.append(middle % (u"%s mm" % L.T.number(t.get("width") or 0), 11.5, u"#1B2430", left + width / 2 - 30, 1))
        for x, w, layer in bands:
            if w >= 14:                                # a thinner one has no room for a number. The list below has them all
                out.append(u'<Path Data="M%.1f,%d V%d" Stroke="#8A8E95" StrokeThickness="0.8"/>' % (x + w / 2, bottom + 2, bottom + 8))
                out.append(middle % (L.T.number(layer["mm"]), 11, u"#5D6168", x + w / 2 - 30, bottom + 9))
    return u'<Canvas Width="%d" Height="%d" HorizontalAlignment="Center" ClipToBounds="True">%s</Canvas>' % (wide, high, u"".join(out))


def tile(i, r):
    mark, words = L.state(r)
    pills = u"".join(u'<Border Background="#EAF0EC" CornerRadius="4" Padding="6,1,6,2" Margin="0,0,5,0">%s</Border>' % text(w, 11)
                     for w in (u"Smoke" if L.rated_hours(r.t) == 0 else L.rating(r.t), L.sound(r.t) and u"STC %s" % L.sound(r.t)) if w)
    tick = (u'<Button x:Name="tick_%d" Style="{StaticResource Tick}" HorizontalAlignment="Right" VerticalAlignment="Top" Margin="0,3,14,0" ToolTip="Bring this one in"/>' % i
            if r.can_come else u"")
    return (u'<Grid x:Name="cell_%d"><Button x:Name="tile_%d" Style="{StaticResource Tile}" Width="164" ToolTip="%s"><StackPanel>'
            u'<Border Background="#FFFFFF" CornerRadius="8,8,0,0" Height="%d" BorderBrush="#F0EBE3" BorderThickness="0,0,0,1">%s</Border>'
            u'<StackPanel Margin="10,7,8,10"><Grid><TextBlock Text="%s" FontFamily="Jost, Segoe UI" FontSize="15" FontWeight="Medium" Margin="0,0,52,0" TextTrimming="CharacterEllipsis"/>'
            u'<TextBlock Text="%s mm" FontSize="12" Foreground="#5D6168" HorizontalAlignment="Right" VerticalAlignment="Bottom"/></Grid>'
            u'<TextBlock Text="%s" FontSize="11.5" Foreground="#5D6168" TextWrapping="Wrap" TextTrimming="CharacterEllipsis" Height="32" Margin="0,2,0,4"/>'
            u'<StackPanel Orientation="Horizontal" Height="20">%s</StackPanel><Grid Margin="0,6,0,0">%s'
            u'<TextBlock Text="%s" FontSize="11.5" Margin="14,0,0,0" TextTrimming="CharacterEllipsis"/></Grid></StackPanel></StackPanel></Button>%s</Grid>'
            % (i, i, say(r.name), HIGH, canvas(r.t, 158, HIGH - 1, 9, HIGH - 10, SCALE, WIDE), say(r.mark or u"No mark"), L.T.number(r.t.get("width") or 0),
               say(L.layers(r.t)), pills, dot(mark, u'Margin="0,5,0,0"'), say(words), tick))


def line(label, inside):
    return (u'<Border BorderBrush="#F0EBE3" BorderThickness="0,1,0,0" Padding="0,7"><Grid><Grid.ColumnDefinitions><ColumnDefinition Width="92"/>'
            u'<ColumnDefinition Width="*"/></Grid.ColumnDefinitions>%s<StackPanel Grid.Column="1">%s</StackPanel></Grid></Border>'
            % (text(label, 12, u"#6B6F76"), inside))


def side(r):
    """all about one wall, as a piece of a window of its own"""
    t = r.t
    out = [line(u"What it is", text(L.what(t)))]
    if r.checks:
        out.append(line(u"To check", u"".join(u"<Grid>%s%s</Grid>" % (dot(L.LOOK, u'Margin="0,6,0,0"'), text(c, more=u'Margin="14,0,0,2"')) for c in r.checks)))
    out += [line(label, text(words) + (small(more) if more else u"")) for label, words, more in L.facts(t)]
    rows = u"".join(
        u'<Grid Margin="0,4,0,3"><Grid.ColumnDefinitions><ColumnDefinition Width="22"/><ColumnDefinition Width="40"/><ColumnDefinition Width="*"/></Grid.ColumnDefinitions>'
        u'<Border Width="13" Height="13" CornerRadius="2" Background="%s" BorderBrush="#1B2430" BorderThickness="1" HorizontalAlignment="Left" VerticalAlignment="Top" Margin="0,2,0,0"/>'
        u'<TextBlock Grid.Column="1" Text="%s" FontSize="12.5"/><StackPanel Grid.Column="2">%s%s</StackPanel></Grid>'
        % (L.FILLS[L.material_kind(x["material"])], L.T.number(x["mm"]) if x["mm"] else u"\u2013", text(x["material"] or u"No material set"),
           text(L.T.function_words(x), 11, u"#6B6F76")) for x in t["layers"])
    if L.insulated(t):
        rows += small(u"Insulation is only in the note, not a layer.", u'Margin="0,3,0,2"')
    out.append(u'<Border BorderBrush="#F0EBE3" BorderThickness="0,1,0,0" Padding="0,7"><StackPanel>%s%s</StackPanel></Border>' % (text(u"Layers and materials", 12, u"#6B6F76"), rows))
    mark, words, more = L.here_words(r)
    out.append(line(u"This project", u"<Grid>%s%s</Grid>%s" % (dot(mark, u'Margin="0,6,0,0"'), text(words, more=u'Margin="14,0,0,0"'), small(more, u'Margin="0,2,0,0"') if more else u"")))
    fields = u"".join(
        u'<Grid Margin="0,5,0,0"><Grid.ColumnDefinitions><ColumnDefinition Width="116"/><ColumnDefinition Width="*"/></Grid.ColumnDefinitions>%s<Border Grid.Column="1" Margin="8,0,0,0">%s</Border></Grid>'
        % (text(k, 11.5, u"#6B6F76"), text(v, 11.5) if v else text(u"empty", 11.5, u"#A4A7AC")) for k, v in L.rest(t))
    if fields:
        out.append(u'<Border BorderBrush="#F0EBE3" BorderThickness="0,1,0,0" Padding="0,7"><StackPanel>%s%s</StackPanel></Border>' % (
            text(u"All its fields" if r.state != L.KEPT else u"The fields that are filled in", 12, u"#6B6F76"), fields))
    return (u'<StackPanel %s><Border Background="#FFFFFF" CornerRadius="12,12,0,0" BorderBrush="#F0EBE3" BorderThickness="0,0,0,1">%s</Border>'
            u'<StackPanel Margin="18,12,18,16"><TextBlock Text="%s" FontFamily="Jost, Segoe UI" FontSize="17" FontWeight="Medium" TextWrapping="Wrap"/>%s%s</StackPanel></StackPanel>'
            % (NS, canvas(t, 300, 184, 28, 150, 1.25, 270, True), say(r.mark or u"No mark"), small(r.name, u'Margin="0,2,0,10"'), u"".join(out)))


# ---- Help me choose ----
def ghost(n, letter, most):
    """the wall that a gap would be, in dashed lines"""
    (a, b), soft = M.built(letter)
    layers = [{"material": m, "mm": mm} for m, mm in [(u"Board", 16)] * a + [(u"Stud", L.STUDS[n])] + [(u"Board", 16)] * b]
    t = {"layers": layers, "width": sum(x["mm"] for x in layers), "params": {u"Wall assembly": u"insulation" if soft else u""}}
    s = L.scale(t, 96, most)
    shapes, _ = L.drawing(t, (104 - t["width"] * s) / 2.0, 8, 74, s)
    return u'<Canvas Width="104" Height="82" HorizontalAlignment="Center" ClipToBounds="True">%s</Canvas>' % u"".join(
        u'<Path Data="%s" Stroke="#B5AFA4" StrokeThickness="0.9" StrokeDashArray="3,2.5"/>' % path for path, _, line_, _ in shapes if path and line_)


def cell(rows, some, n, letter, at, most):
    """one place of the table: the walls that are built this way, or a gap"""
    name = u'<TextBlock Text="P%d%s" FontFamily="Jost, Segoe UI" FontSize="16" FontWeight="Medium" Foreground="%s" Margin="9,6,6,3"/>'
    tick = (u'<Button x:Name="many_%d_%s" Style="{StaticResource Tick}" HorizontalAlignment="Right" VerticalAlignment="Top" Margin="0,%s,2,0" '
            u'ToolTip="Tick several, also with other studs, and make them together"/>')
    if not some:                                       # the tick lies over the button, not in it: a click on it would count for both
        return (u'<Grid %s><Button x:Name="gap_%d_%s" Style="{StaticResource Picture}"><Grid MinHeight="186"><Rectangle x:Name="line_%d_%s" Stroke="#BDB6AA" StrokeThickness="1.2" StrokeDashArray="3,2.5" RadiusX="8" RadiusY="8"/>'
                u'<StackPanel>%s%s%s%s</StackPanel></Grid></Button>%s</Grid>' % (at, n, letter, n, letter, ghost(n, letter, most), name % (n, letter, u"#6B6F76"),
                                                             text(M.short(n, letter), 11, u"#5D6168", u'Margin="9,0,6,5"'), text(u"None found", 11, u"#9A5B12", u'Margin="9,0,6,8"'), tick % (n, letter, 83)))
    lacks, title = N.missing(some, rows), name % (n, letter, u"#1B2430")
    if lacks:
        title = u"<Grid>%s%s</Grid>" % (title, tick % (n, letter, 2))
    ways = u"".join(
        u'<Button x:Name="way_%d" Style="{StaticResource Way}" ToolTip="%s"><StackPanel Orientation="Horizontal">%s<TextBlock Text="%s" FontSize="11"/></StackPanel></Button>'
        % (i, say(rows[i].name), dot(L.LOOK if rows[i].checks else L.OK, u'Margin="0,4,5,0"') if rows[i].checks or rows[i].is_here else u"", say(M.way(rows[i].t))) for i in some)
    if lacks:
        ways += u'<Button x:Name="gap_%d_%s" Style="{StaticResource Way}" ToolTip="No wall is built this way without a rating"><TextBlock Text="+ No rating" FontSize="11"/></Button>' % (n, letter)
    return (u'<Border x:Name="place_%d_%s" %s MinHeight="186" Background="#FFFDF9" BorderBrush="#E2DCD2" BorderThickness="1.5" CornerRadius="8"><StackPanel>'
            u'<Button x:Name="picture_%d_%s" Style="{StaticResource Picture}"><Border Background="#FFFFFF" CornerRadius="7,7,0,0" BorderBrush="#F0EBE3" BorderThickness="0,0,0,1">%s</Border></Button>'
            u'%s<StackPanel Margin="8,0,4,5">%s</StackPanel></StackPanel></Border>'
            % (n, letter, at, n, letter, canvas(rows[some[0]].t, 104, 82, 8, 74, most, 96), title, ways))


def chooser(rows, places, others, height):
    """the second view: a stud size and a rating to pick, the boards across, insulation down, and a gap where no wall is"""
    pick = lambda label, row, names: (u'<TextBlock Grid.Row="%d" Text="%s" FontFamily="Jost, Segoe UI" FontSize="13" FontWeight="Medium" Foreground="#5D6168" Margin="0,5,0,0"/>'
                                      u'<WrapPanel Grid.Row="%d" Grid.Column="1">%s</WrapPanel>' % (row, label, row, u"".join(
                                          u'<Button x:Name="%s" Content="%s" Style="{StaticResource Chip}"/>' % x for x in names)))
    tables = u""
    for n in sorted(L.STUDS):
        most = min(.5, 96.0 / (L.STUDS[n] + 64))
        inside = u"".join(u'<StackPanel Grid.Column="%d" Margin="2,0,4,8">%s%s</StackPanel>' % (
            c + 1, u'<TextBlock Text="%s" FontFamily="Jost, Segoe UI" FontSize="13" FontWeight="Medium"/>' % title, text(more, 11, u"#6B6F76")) for c, (_, title, more) in enumerate(M.COLUMNS))
        for row, soft in ((1, False), (2, True)):
            inside += u'<TextBlock Grid.Row="%d" Text="%s" FontFamily="Jost, Segoe UI" FontSize="13" FontWeight="Medium" TextWrapping="Wrap" VerticalAlignment="Center"/>' % (
                row, u"With insulation" if soft else u"No insulation")
            for c, (boards, _, _) in enumerate(M.COLUMNS):
                letter = M.letter_of(boards, soft)
                if letter is not None:
                    inside += cell(rows, places[n].get(letter), n, letter, u'Grid.Row="%d" Grid.Column="%d" Margin="0,0,8,8"' % (row, c + 1), most)
        if others[n]:
            inside += u'<Border Grid.Row="3" Grid.ColumnSpan="7">%s</Border>' % small(
                u"Built in another way, so only in All walls: %s." % u", ".join(rows[i].mark for i in others[n]), u'Margin="0,2,0,4"')
        tables += (u'<Grid x:Name="table_%d"><Grid.ColumnDefinitions><ColumnDefinition Width="72"/>%s</Grid.ColumnDefinitions><Grid.RowDefinitions>%s</Grid.RowDefinitions>%s</Grid>'
                   % (n, u'<ColumnDefinition Width="*"/>' * len(M.COLUMNS), u'<RowDefinition Height="Auto"/>' * 4, inside))
    legend = u'<Grid Margin="0,2,0,4">%s%s</Grid>' % (dot(L.OK, u'Margin="0,5,0,0"'), small(
        u"In this project. A dashed box is a gap: no open project or saved list has that wall. Click it to see how Poch\u00e9 would make it, or tick several to make them together.", u'Margin="14,0,0,0"'))
    return (
        u'<Grid x:Name="choose_g" Grid.Row="1" Grid.RowSpan="2"><Grid.RowDefinitions><RowDefinition Height="Auto"/><RowDefinition Height="*"/></Grid.RowDefinitions>'
        u'<Grid Margin="0,0,0,6"><Grid.ColumnDefinitions><ColumnDefinition Width="92"/><ColumnDefinition Width="*"/></Grid.ColumnDefinitions>'
        u'<Grid.RowDefinitions><RowDefinition Height="Auto"/><RowDefinition Height="Auto"/></Grid.RowDefinitions>%s%s</Grid>'
        u'<Grid Grid.Row="1"><Grid.ColumnDefinitions><ColumnDefinition Width="*"/><ColumnDefinition Width="306"/></Grid.ColumnDefinitions>'
        u'<ScrollViewer VerticalScrollBarVisibility="Auto" Margin="0,0,10,0"><StackPanel>%s%s</StackPanel></ScrollViewer>'
        u'<Border Grid.Column="1" Background="#FFFDF9" BorderBrush="#E6E0D7" BorderThickness="1" CornerRadius="12" VerticalAlignment="Top"><Grid MaxHeight="%d">'
        u'<TextBlock x:Name="nopick_tb" Foreground="#5D6168" TextWrapping="Wrap" Margin="18"/>'
        u'<ScrollViewer x:Name="help_sv" VerticalScrollBarVisibility="Auto"><Border x:Name="help_g"/></ScrollViewer></Grid></Border></Grid></Grid>'
        % (pick(u"Stud size", 0, [(u"stud_%d" % n, u"%s  %d of %d" % (u"%d mm%s" % (L.STUDS[n], u" furring" if n == 1 else u""), len(places[n]), M.MANY)) for n in sorted(L.STUDS)]),
           pick(u"Fire rating", 1, [(u"rate_%s" % k, words) for k, words in M.RATINGS]), tables, legend, height - 128))


def explain(rows, i, some, n, letter):
    """one wall in plain words, how its mark reads, and the same wall with other ratings"""
    r = rows[i]
    head = lambda words: (u'<Border BorderBrush="#F0EBE3" BorderThickness="0,1,0,0" Padding="0,9,0,4" Margin="0,10,0,0"><TextBlock Text="%s" FontFamily="Jost, Segoe UI" '
                          u'FontSize="11" FontWeight="Medium" Foreground="#6B6F76"/></Border>' % D.esc(D.spaced(words)))
    out = u"".join(u"<Grid>%s%s</Grid>" % (dot(L.LOOK, u'Margin="0,6,0,0"'), text(c, more=u'Margin="14,2,0,0"')) for c in r.checks)
    reads = u"".join(u'<Grid Margin="0,2"><TextBlock Text="%s" FontFamily="Jost, Segoe UI" FontSize="15" FontWeight="Medium" Foreground="@ACCENT@"/>%s</Grid>'
                     % (piece, text(words, more=u'Margin="36,2,0,0"')) for piece, words in M.key(r.mark))
    out += head(u"How to read the mark") + (reads or text(u"This mark doesn\u2019t follow the usual way.")) + head(u"The same wall, other ratings")
    for j, mark, rated, words in M.family(rows, some, n, letter):
        cells = u"".join(u'<TextBlock Text="%s" Grid.Column="%d" FontSize="%s" Foreground="%s" TextTrimming="CharacterEllipsis"/>' % (say(w), c, s, colour) for c, (w, s, colour) in enumerate((
            (mark, 12.5, u"#1B2430" if j is not None else u"#8A8E95"), (rated, 12, u"#1B2430" if j is not None else u"#8A8E95"), (words, 11, u"#6B6F76"))))
        out += (u'<Border CornerRadius="5" Padding="6,4" Margin="-6,0"%s><Grid><Grid.ColumnDefinitions><ColumnDefinition Width="60"/><ColumnDefinition Width="66"/>'
                u'<ColumnDefinition Width="*"/></Grid.ColumnDefinitions>%s</Grid></Border>' % (u' Background="#E6F1EE"' if j == i else u"", cells))
    return (u'<StackPanel %s><Border Background="#FFFFFF" CornerRadius="12,12,0,0" BorderBrush="#F0EBE3" BorderThickness="0,0,0,1">%s</Border>'
            u'<StackPanel Margin="18,10,18,14"><TextBlock Text="%s" FontFamily="Jost, Segoe UI" FontSize="17" FontWeight="Medium"/>%s%s</StackPanel></StackPanel>'
            % (NS, canvas(r.t, 280, 166, 28, 134, 1.25, 250, True), say(r.mark), text(M.sentence(n, letter, r.t), 13, more=u'Margin="0,2,0,2"'), out)).replace(u"@ACCENT@", ACCENT)


def explain_gap(n, letter, r, why):
    """a wall that nobody has: how it would be made from this project's walls, or why it can't be"""
    mark, (_, soft) = u"P%d%s" % (n, letter), M.built(letter)
    row = lambda label, inside: line(label, inside)
    if r:
        rows = [row(u"Name", text(r.name)), row(u"Layers", u"".join(text(u"%s  %s" % (L.T.number(x["mm"]), x["material"])) for x in r.t["layers"])),
                row(u"Assembly", text(L.note(r.t))) if r.field else u"",
                row(u"STC", text(u"%d, code row %s" % r.sound[:2]) + small(u"The row asks for %s." % r.sound[2])) if r.sound else u"", row(u"From", text(u"%s, for all the rest" % r.start.mark)),
                row(u"Left empty", text(u", ".join(r.empty))) if r.empty else u""]
        inside = u"".join(rows)
        picture = canvas(r.t, 280, 166, 28, 134, 1.25, 250, True)
    else:
        inside, picture = text(why), ghost(n, letter, .5)
    return (u'<StackPanel %s><Border Background="#FFFFFF" CornerRadius="12,12,0,0" BorderBrush="#F0EBE3" BorderThickness="0,0,0,1">%s</Border>'
            u'<StackPanel Margin="18,10,18,14"><TextBlock Text="%s" FontFamily="Jost, Segoe UI" FontSize="17" FontWeight="Medium"/>%s%s%s</StackPanel></StackPanel>'
            % (NS, picture, mark, text(M.sentence(n, letter, {"name": u"", "fire_rating": u""}), 13, more=u'Margin="0,2,0,2"'),
               text(u"There is no such wall yet. Poch\u00e9 can make it from your other walls:" if r else u"There is no such wall yet.", 12.5, u"#9A5B12", u'Margin="0,4,0,10"'),
               inside + small(u"Only without a rating. A rated one needs its own fire reference, and that is yours to choose.", u'Margin="0,8,0,0"')))


def groups(rows):
    """[(title, [index of a row])], in the order of the rows."""
    return F.groups(rows)


def body(rows, height, families, left, phase, places, others):
    chips = u"".join(u'<Button x:Name="%s_b" Style="{StaticResource Chip}"/>' % n for n in (u"all", u"new", u"here", u"rated", u"check"))
    lists = u"".join(
        u'<StackPanel x:Name="group_%d"><Grid Margin="0,4,14,8"><TextBlock Text="%s" FontFamily="Jost, Segoe UI" FontSize="12" FontWeight="Medium" Foreground="#6B6F76"/>'
        u'<TextBlock x:Name="many_%d" FontSize="12" Foreground="#6B6F76" HorizontalAlignment="Right"/></Grid><WrapPanel>%s</WrapPanel></StackPanel>'
        % (g, D.esc(D.spaced(title)), g, u"".join(tile(i, rows[i]) for i in some)) for g, (title, some) in enumerate(groups(rows)))
    if left:
        lists += small(u"%s left out. The library shows the P, S and W types, one concrete wall and one block wall%s." % (
            u"1 other wall type is" if left == 1 else u"%d other wall types are" % left, u". From another project only the ones built in %s, and the older partitions that complete the set" % phase if phase else u""), u'Margin="2,6,20,8"')
    return (
        u'<Grid Height="%d"><Grid.Resources>%s</Grid.Resources><Grid.RowDefinitions><RowDefinition Height="Auto"/><RowDefinition Height="Auto"/><RowDefinition Height="*"/></Grid.RowDefinitions>%s%s'
        u'<StackPanel Orientation="Horizontal" HorizontalAlignment="Right" VerticalAlignment="Top"><Button x:Name="every_b" Content="All walls" Style="{StaticResource Chip}"/>'
        u'<Button x:Name="help_b" Content="Help me choose" Style="{StaticResource Chip}"/></StackPanel>'
        u'<Grid x:Name="find_g" Grid.Row="1" Margin="0,0,0,8"><Grid.ColumnDefinitions><ColumnDefinition Width="240"/><ColumnDefinition Width="*"/></Grid.ColumnDefinitions>'
        u'<TextBox x:Name="search_tb" VerticalAlignment="Center"/><TextBlock x:Name="hint_tb" Text="Search a mark or a material" Foreground="#A4A7AC" Margin="13,0,0,0" '
        u'VerticalAlignment="Center" IsHitTestVisible="False"/><WrapPanel Grid.Column="1" Margin="14,6,0,0">%s</WrapPanel></Grid>'
        u'<Grid x:Name="every_g" Grid.Row="2"><Grid.ColumnDefinitions><ColumnDefinition Width="*"/><ColumnDefinition Width="326"/></Grid.ColumnDefinitions>'
        u'<ScrollViewer VerticalScrollBarVisibility="Auto" Margin="0,0,14,0"><StackPanel><TextBlock x:Name="none_tb" Foreground="#5D6168" TextWrapping="Wrap" Margin="2,10,20,8"/>%s'
        u'</StackPanel></ScrollViewer>'
        u'<Border Grid.Column="1" Background="#FFFDF9" BorderBrush="#E6E0D7" BorderThickness="1" CornerRadius="12" VerticalAlignment="Top"><Grid MaxHeight="%d">'
        u'<TextBlock x:Name="pick_tb" Text="Pick a wall to see more." Foreground="#5D6168" Margin="18"/>'
        u'<ScrollViewer x:Name="side_sv" VerticalScrollBarVisibility="Auto"><Border x:Name="side_g"/></ScrollViewer></Grid></Border></Grid></Grid>'
        % (height, F.LOOK + TICK, F.tabs(u"walls", families, len(rows)), chooser(rows, places, others, height), chips, lists, height - 104))


def parse(xaml):
    """a piece of a window from its text"""
    from System.Windows.Markup import XamlReader
    return XamlReader.Parse(xaml)


class _Walls(D.PocheWindow):
    def __init__(self, rows, project, families, left, ticked, phase, others, one, changes):
        self.rows, self.project, self.what, self.open, self.ticked = rows, project, L.ALL, None, set()
        self.places, self.others = M.table(rows)
        self.at = dict((i, (n, letter)) for n, cells in self.places.items() for letter, some in cells.items() for i in some)
        self.helping, self.one, self.stud, self.rate = False, None, None, M.ANY
        self.gap, self.new, self.changes, self.marked = None, None, changes, {}
        width, height = F._room()
        if [r for r in rows if r.can_come]:
            foot = u"The materials come along. You see a preview first. A wall type that is already here never changes."
        else:
            foot = u"To bring walls in, open the project that has them in this same Revit." if project else u"To bring walls in, open your project first."
        self.foot = foot
        D.PocheWindow.__init__(self, u"Your library", body(rows, height, families, left, phase, self.places, self.others),
                               [(u"clear_b", u"Clear", u"secondary"), (u"bring_b", u"Bring in walls", u"primary")],
                               message=L.top(rows, project), eyebrow=u"Library", section="families", width=width, foot=foot,
                               links=u'<Button x:Name="phase_b" Content="Change the phase" Style="{StaticResource Link}"/>' if others else u"")
        self.groups = groups(rows)
        for i, r in enumerate(rows):
            getattr(self, "tile_%d" % i).Click += self._pick(i)
            if r.can_come:
                getattr(self, "tick_%d" % i).Click += self._tick(i)
        for button, what in self._chips():
            button.Click += self._show(what)
        self.tab_families.Click += lambda s, a: self.done((FAMILIES, None))
        if others:
            self.phase_b.Click += lambda s, a: self.done((PHASE, None))
        self.search_tb.TextChanged += lambda s, a: self.refresh()
        self.clear_b.Click += self._clear
        self.bring_b.Click += lambda s, a: self._bring()
        self.refresh()
        for i in [i for i, r in enumerate(rows) if r in ticked]:
            self._tick(i)(None, None)
        self.count()
        self.pick((sorted(self.ticked) + [i for i, r in enumerate(rows) if r.can_come] + list(range(len(rows))) + [None])[0])
        self._ready()
        start = [i for i, r in enumerate(rows) if one is r and i in self.at]
        self.view(bool(start), start[0] if start else None)
        if isinstance(one, list):
            self.view(True)
            for n, letter in one if len(one) > 1 else []:
                self._mark(n, letter)(None, None)
            self.choose_gap(*one[0])
        self.search_tb.Focus()

    def _ready(self):
        """the buttons of Help me choose"""
        for i in self.at:
            getattr(self, "way_%d" % i).Click += self._choose(i)
        for n, cells in self.places.items():
            getattr(self, "stud_%d" % n).Click += self._stud(n)
            for letter in cells:
                getattr(self, "picture_%d_%s" % (n, letter)).Click += self._place(n, letter)
        for n in self.places:
            for letter in list(L.BOARDS) + list(L.PLAIN):
                if N.missing(self.places[n].get(letter), self.rows):
                    getattr(self, "gap_%d_%s" % (n, letter)).Click += self._gap(n, letter)
                    getattr(self, "many_%d_%s" % (n, letter)).Click += self._mark(n, letter)
        for k, _ in M.RATINGS:
            getattr(self, "rate_%s" % k).Click += self._rate(k)
        self.every_b.Click += lambda s, a: self.view(False)
        self.help_b.Click += lambda s, a: self.view(True)
        F._see(self.every_b, bool(self.at))
        F._see(self.help_b, bool(self.at))

    def view(self, helping, one=None):
        """All walls, or Help me choose. The second one starts at the wall that was open"""
        self.helping = helping
        self.every_b.Tag, self.help_b.Tag = u"" if helping else u"on", u"on" if helping else u""
        for control, yes in ((self.find_g, not helping), (self.every_g, not helping), (self.choose_g, helping)):
            F._see(control, yes)
        if helping:
            one = one if one is not None else self.open if self.open in self.at else self.one
            if one is None:
                one = ([i for i in sorted(self.at) if self.rows[i].can_come] + sorted(self.at))[0]
            self.rate = self.rate if M.FITS[self.rate](M.hours(self.rows[one].t)) else M.ANY
            self.choose(one, self.at[one][0])
        self.count()

    def choose(self, one, stud):
        """show the table of this stud size, with this wall picked. None = the first one that fits the rating"""
        self.stud, fits, self.gap, self.new = stud, M.FITS[self.rate], None, None
        right = [i for _, some in sorted(self.places[stud].items()) for i in some if fits(M.hours(self.rows[i].t))]
        self.one = one if one in right else right[0] if right else None
        for n, cells in self.places.items():
            getattr(self, "stud_%d" % n).Tag = u"on" if n == stud else u""
            F._see(getattr(self, "table_%d" % n), n == stud)
            for letter, some in cells.items():
                place = getattr(self, "place_%d_%s" % (n, letter))
                place.BorderBrush = F.brush(ACCENT if self.one in some else u"#E2DCD2")
                place.Opacity = 1 if [i for i in some if fits(M.hours(self.rows[i].t))] else .35
                for i in some:
                    getattr(self, "way_%d" % i).Tag = u"on" if i == self.one else u""
            self._mark_gaps(n)
        for k, _ in M.RATINGS:
            getattr(self, "rate_%s" % k).Tag = u"on" if k == self.rate else u""
        F._see(self.help_sv, self.one is not None)
        F._see(self.nopick_tb, self.one is None)
        self.nopick_tb.Text = u"No wall with this stud%s. Pick another stud size or rating." % (u"" if self.rate == M.ANY else u" and rating")
        if self.one is not None:
            n, letter = self.at[self.one]
            self.help_g.Child = parse(explain(self.rows, self.one, self.places[n][letter], n, letter))
            self.help_sv.ScrollToTop()
        self.count()

    def _mark_gaps(self, n):
        for letter in list(L.BOARDS) + list(L.PLAIN):
            some, on = self.places[n].get(letter), self.gap == (n, letter)
            if not some:
                getattr(self, "line_%d_%s" % (n, letter)).Stroke = F.brush(ACCENT if on else u"#BDB6AA")
            elif N.missing(some, self.rows):
                getattr(self, "gap_%d_%s" % (n, letter)).Tag = u"on" if on else u""
                if on:
                    getattr(self, "place_%d_%s" % (n, letter)).BorderBrush = F.brush(ACCENT)

    def choose_gap(self, n, letter):
        """show how this missing wall would be made"""
        self.rate = M.ANY
        self.choose(None, n)
        for i in [self.one] if self.one is not None else []:
            m, other = self.at[i]
            getattr(self, "way_%d" % i).Tag = u""
            getattr(self, "place_%d_%s" % (m, other)).BorderBrush = F.brush(u"#E2DCD2")
        self.one, self.gap = None, (n, letter)
        self.new, why = N.make(self.rows, n, letter) if self.project else (None, u"Open your project first.")
        if self.new and not self.changes:
            self.new, why = None, u"This project is read-only, so nothing can be made in it."
        self._mark_gaps(n)
        F._see(self.nopick_tb, False)
        F._see(self.help_sv, True)
        self.help_g.Child = parse(explain_gap(n, letter, self.new, why))
        self.help_sv.ScrollToTop()
        self.count()

    def _gap(self, n, letter):
        return lambda s, a: self.choose_gap(n, letter)

    def _mark(self, n, letter):
        """tick a gap, or take the tick off. It shows the wall too, and one that can't be made gets no tick"""
        def click(sender, args):
            self.choose_gap(n, letter)
            if self.marked.pop((n, letter), None) is None and self.new:
                self.marked[(n, letter)] = self.new
            getattr(self, "many_%d_%s" % (n, letter)).Tag = u"on" if (n, letter) in self.marked else u""
            self.count()
        return click

    def _choose(self, i):
        def click(sender, args):
            if not M.FITS[self.rate](M.hours(self.rows[i].t)):
                self.rate = M.ANY                      # a wall that is picked by hand goes before the filter
            self.choose(i, self.stud)
        return click

    def _place(self, n, letter):
        def click(sender, args):
            some = self.places[n][letter]
            fits = [i for i in some if M.FITS[self.rate](M.hours(self.rows[i].t))]
            self._choose((fits or some)[0])(None, None)
        return click

    def _stud(self, n):
        return lambda s, a: self.choose(None, n)

    def _rate(self, k):
        def click(sender, args):
            self.rate = k
            self.choose(self.one, self.stud)
        return click

    def _chips(self):
        return ((self.all_b, L.ALL), (self.new_b, L.NEW), (self.here_b, L.HERE), (self.rated_b, L.RATED), (self.check_b, L.CHECK))

    def refresh(self):
        """what the filter and the search leave"""
        words = self.search_tb.Text or u""
        F._see(self.hint_tb, not words)
        kept = L.shown(self.rows, self.what, words)
        names = {L.ALL: u"All", L.NEW: u"Not here yet", L.HERE: u"In this project", L.RATED: u"Fire or smoke", L.CHECK: u"To check"}
        for button, what in self._chips():
            button.Content = u"%s %d" % (names[what], len(L.shown(self.rows, what)))
            button.Tag = u"on" if what == self.what else u""
            F._see(button, bool(self.project) or what not in (L.HERE, L.NEW))
        for g, (_, some) in enumerate(self.groups):
            fits = [i for i in some if self.rows[i] in kept]
            for i in some:
                F._see(getattr(self, "cell_%d" % i), i in fits)
            getattr(self, "many_%d" % g).Text = u"%d" % len(fits)
            F._see(getattr(self, "group_%d" % g), bool(fits))
        self.none_tb.Text = u"" if kept else u"Nothing fits. Try another word or another button above." if self.rows else (
            u"No P, S or W types found. Open a project that has them, or run Survey Types in it once.")
        F._see(self.none_tb, not kept)

    def count(self):
        marks = [u"P%d%s" % k for k in sorted(self.marked)] if self.helping else []
        self.foot_tb.Text = u"Ticked: %s. You see one preview, and one undo takes them all back." % u", ".join(marks) if marks else self.foot
        F._see(self.clear_b, bool(marks) or not self.helping)
        if marks:                                      # the ticks go before the wall that is shown
            self.bring_b.Content = u"Make %s" % (marks[0] if len(marks) == 1 else u"%d walls" % len(marks))
            self.bring_b.IsEnabled = self.clear_b.IsEnabled = True
            return
        if self.helping and self.gap:
            self.bring_b.Content = u"Make P%d%s" % self.gap
            self.bring_b.IsEnabled = bool(self.new)
            return
        if self.helping:
            r = self.rows[self.one] if self.one is not None else None
            self.bring_b.Content = u"Bring in %s" % (r.mark if r else u"a wall")
            self.bring_b.IsEnabled = bool(r and r.can_come)
            return
        n = len(self.ticked)
        self.bring_b.Content = u"Bring in %s" % (L.many(n, u"wall") if n else u"walls")
        self.bring_b.IsEnabled = self.clear_b.IsEnabled = bool(n)

    def pick(self, i):
        self.open = i
        for n in range(len(self.rows)):
            getattr(self, "tile_%d" % n).Tag = u"on" if n == i else u""
        F._see(self.side_sv, i is not None)
        F._see(self.pick_tb, i is None)
        if i is not None:
            self.side_g.Child = parse(side(self.rows[i]))
            self.side_sv.ScrollToTop()

    def _pick(self, i):
        return lambda s, a: self.pick(i)

    def _tick(self, i):
        def click(sender, args):
            self.ticked ^= set([i])
            getattr(self, "tick_%d" % i).Tag = u"on" if i in self.ticked else u""
            self.count()
        return click

    def _clear(self, sender, args):
        if self.helping:
            for k in self.marked:
                getattr(self, "many_%d_%s" % k).Tag = u""
            self.marked = {}
            self.count()
            return
        for i in self.ticked:
            getattr(self, "tick_%d" % i).Tag = u""
        self.ticked = set()
        self.count()

    def _show(self, what):
        def click(sender, args):
            self.what = what
            self.refresh()
        return click

    def _bring(self):
        if self.helping and self.marked:
            self.done((MAKE, [self.marked[k] for k in sorted(self.marked)]))
        elif self.helping and self.gap:
            if self.new:
                self.done((MAKE, [self.new]))
        elif self.helping:
            if self.one is not None and self.rows[self.one].can_come:
                self.done((ONE, [self.rows[self.one]]))
        elif self.ticked:
            self.done((BRING, [self.rows[i] for i in sorted(self.ticked)]))


def show(rows, project, families=None, left=0, ticked=(), phase=u"", others=False, one=None, changes=True):
    """project = the name of the open project, or None. families = how many the other tab has. left = wall types that are left out.
    ticked = the rows that start with a tick. phase = whose walls of other projects are offered, others = True to offer another phase.
    one = the row to start at in Help me choose, or [(stud, letter)] for gaps: several of them start with a tick. changes = False when nothing can be made here"""
    w = _Walls(rows, project, families, left, ticked, phase, others, one, changes)
    w.ShowDialog()
    return w.result or (None, None)
