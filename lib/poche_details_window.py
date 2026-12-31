# -*- coding: utf-8 -*-
"""Detail Starter's three windows: pick the details and the sheet, check what the notes say, then look at the sheet
before anything is made. They only show and pick. None of them touches the model or writes a file.

    pick(state)                 -> LOOK | GO | SET | None     what was ticked is in the state
    words(state, table, alone)  -> ADD | GO | BACK | None     what the notes say now is in state.words, which are wanted in state.ticks
    preview(plan, sheet number) -> True to make it; with here, the keynotes of a detail that is placed already
"""
import poche_dialogs as D
import poche_details as P

EYE = u"Detail Starter"
LOOK, GO, SET, ADD, BACK = u"look", u"go", u"set", u"add", u"back"
GREY, FAINT = u"#6B6F76", u"#B9B4AB"
CAPS = u'Foreground="#6B6F76" FontFamily="Jost, Segoe UI" FontSize="10.5" FontWeight="Medium"'


def _n(v):
    return u"%.3f" % v


# ---- drawing -------------------------------------------------------------------------------
def drawing(view, scale, left, top, thin):
    """a detail's own lines, as XAML. scale: screen units for a mm on paper. thin: the thinnest line, on screen."""
    out = []
    for p in view.get(u"sketch") or []:
        w = p.get(u"w") or 0
        out.append(u'<Path Data="%s" Fill="%s"%s/>' % (
            D.esc(p[u"d"]), D.esc(p.get(u"fill") or u"Transparent"),
            (u' Stroke="#1B2430" StrokeThickness="%s"%s' % (_n(max(w, thin / scale)), u' StrokeDashArray="6 3"' if p.get(u"dash") else u""))
            if w else u""))
    return (u'<Canvas Canvas.Left="%s" Canvas.Top="%s"><Canvas.RenderTransform><ScaleTransform ScaleX="%s" ScaleY="%s"/>'
            u'</Canvas.RenderTransform>%s</Canvas>' % (_n(left), _n(top), _n(scale), _n(scale), u"".join(out)))


def thumb(view, wide=112.0, high=78.0):
    x0, x1, y0, y1 = view[u"box"]
    w, h = (x1 - x0) / float(view[u"scale"]), (y1 - y0) / float(view[u"scale"])
    k = min(wide / w, high / h)
    return u'<Canvas Width="%s" Height="%s" ClipToBounds="True">%s</Canvas>' % (
        _n(wide), _n(high), drawing(view, k, (wide - w * k) / 2, (high - h * k) / 2, 0.6))


def _rect(x, y, w, h, stroke, dash=False, fill=u"Transparent"):
    return u'<Rectangle Canvas.Left="%s" Canvas.Top="%s" Width="%s" Height="%s" Stroke="%s" StrokeThickness="1" Fill="%s"%s/>' % (
        _n(x), _n(y), _n(w), _n(h), stroke, fill, u' StrokeDashArray="4 3"' if dash else u"")


def _words(x, y, text, size=10.5, colour=u"#1B2430"):
    return u'<TextBlock Canvas.Left="%s" Canvas.Top="%s" Text="%s" FontSize="%s" Foreground="%s"/>' % (
        _n(x), _n(y), D.esc(text), _n(size), colour)


def sheet_xaml(plan, notes=True, wide=760.0, high=500.0):
    """the sheet with what is there (dashed) and what will be made."""
    boxes = [b[:4] for b in plan.spots] + ([plan.list_spot[:4]] if plan.list_spot and notes else [])
    right = max([plan.sheet[0]] + [b[2] for b in boxes])
    low = min([0.0] + [b[1] for b in boxes])
    k = min(wide / right, high / (plan.sheet[1] - low))
    top = plan.sheet[1]

    def spot(b):
        return b[0] * k, (top - b[3]) * k, (b[2] - b[0]) * k, (b[3] - b[1]) * k
    out = [_rect(0, 0, plan.sheet[0] * k, top * k, u"#1B2430", fill=u"#FFFFFF")]
    out += [_rect(*(spot(t) + (FAINT, True))) for t in plan.taken]
    for i, v in enumerate(plan.views):
        left, up = plan.drawing(i)
        s, (x0, _, _, y1) = float(v[u"scale"]), v[u"box"]
        out.append(drawing(v, k, left * k, (top - up) * k, 0.5))
        for _, note, code in plan.tags(i) if notes else []:
            a, corner, b, middle = P.leader(v, note)
            points = [((left + (x - x0) / s) * k, (top - up + (y1 - y) / s) * k) for x, y in [a] + ([corner] if corner else []) + [b]]
            out.append(u'<Polyline Points="%s" Stroke="%s" StrokeThickness="0.6"/>' % (
                u" ".join(u"%s,%s" % (_n(x), _n(y)) for x, y in points), GREY))
            size = 2.4 * k
            if size >= 3:                                            # smaller can't be read, so it isn't drawn
                out.append(_words((left + (middle[0] - x0) / s - P.TAG / 2 + 1) * k,
                                  (top - up + (y1 - middle[1]) / s) * k - size * 0.68, code, size, GREY))
        x, y, _, h = spot(plan.spots[i])
        out.append(_words(x, y + h - P.TITLE * k + 1, u"%s   1 : %d" % (v[u"title"], v[u"scale"])))
    if plan.list_spot and notes:
        x, y, w, h = spot(plan.list_spot)
        out += [_rect(x, y, w, h, GREY), _words(x + 6, y + 4, u"Keynote list", colour=GREY)]
    return u'<Canvas Width="%s" Height="%s">%s</Canvas>' % (_n(right * k + 1), _n((top - low) * k + 1), u"".join(out))


# ---- the first window ------------------------------------------------------------------------
def _list(name, multi, items, high):
    style = D.ITEM_STYLE.replace(u"@CHECKVIS@", u"Visible" if multi else u"Collapsed")
    return (u'<ListBox x:Name="%s" BorderThickness="0" Background="Transparent" Height="%d" SelectionMode="%s" '
            u'HorizontalContentAlignment="Stretch" ScrollViewer.HorizontalScrollBarVisibility="Disabled" '
            u'VirtualizingStackPanel.IsVirtualizing="False"><ListBox.Resources><Style TargetType="ScrollBar" '
            u'BasedOn="{StaticResource Thin}"/></ListBox.Resources>%s%s</ListBox>'
            % (name, high, u"Multiple" if multi else u"Single", style, u"".join(items)))


def _line(dot, text, sub=u""):
    return (u'<StackPanel Orientation="Horizontal" Margin="0,0,0,8"><Ellipse Width="7" Height="7" Fill="%s" '
            u'VerticalAlignment="Top" Margin="0,5,9,0"/><StackPanel Width="250"><TextBlock Text="%s" TextWrapping="Wrap"/>%s'
            u'</StackPanel></StackPanel>' % (dot, D.esc(text), u'<TextBlock Text="%s" Foreground="#5D6168" FontSize="12" '
                                             u'TextWrapping="Wrap"/>' % D.esc(sub) if sub else u""))


class State(object):
    """what the window shows, and what was picked in it. The button fills in the first part."""
    def __init__(self, sets):
        self.sets, self.set, self.ticked, self.sheet, self.search = sets, sets[0], None, None, u""
        self.sheets, self.stops, self.matches, self.words, self.ticks = [], {}, {}, {}, {}

    def open(self, s):
        self.set, self.ticked = s, None

    def views(self):
        """the ticked details that can be made."""
        return [v for v in self.set[u"views"] if v[u"title"] in (self.ticked or []) and v[u"title"] not in self.stops]


def _count(n, one, many):
    return (one if n == 1 else many) % n


class _Pick(D.PocheWindow):
    def __init__(self, state):
        self.state, s = state, state.set
        if state.ticked is None:                                     # first look: everything that can be made
            state.ticked = [v[u"title"] for v in s[u"views"] if v[u"title"] not in state.stops]
        sets = [u'<ListBoxItem Tag="%d"><StackPanel><TextBlock Text="%s" TextWrapping="Wrap"/><TextBlock Text="%s" '
                u'Foreground="#5D6168" FontSize="12"/></StackPanel></ListBoxItem>'
                % (i, D.esc(x[u"name"]), _count(len(x[u"views"]), u"%d detail", u"%d details")) for i, x in enumerate(state.sets)]
        views = []
        for i, v in enumerate(s[u"views"]):
            stop = state.stops.get(v[u"title"])
            views.append(
                u'<ListBoxItem Tag="%d"><Grid><Grid.ColumnDefinitions><ColumnDefinition Width="128"/><ColumnDefinition Width="*"/>'
                u'</Grid.ColumnDefinitions>%s<StackPanel Grid.Column="1" VerticalAlignment="Center"><TextBlock Text="%s" '
                u'FontSize="14" TextWrapping="Wrap"/><TextBlock Text="1 : %d, Fine" Foreground="#5D6168" FontSize="12"/>'
                u'<TextBlock Text="%s" Foreground="%s" FontSize="12" TextWrapping="Wrap"/></StackPanel></Grid></ListBoxItem>'
                % (i, thumb(v), D.esc(v[u"title"]), v[u"scale"], D.esc(stop or u"Loaded"), u"#B45309" if stop else u"#5D6168"))
        sheets = [u'<ListBoxItem Tag="%d"><Grid><Grid.ColumnDefinitions><ColumnDefinition Width="66"/><ColumnDefinition Width="*"/>'
                  u'<ColumnDefinition Width="Auto"/></Grid.ColumnDefinitions><TextBlock Text="%s"/><TextBlock Grid.Column="1" '
                  u'Text="%s" TextTrimming="CharacterEllipsis"/><TextBlock Grid.Column="2" Text="%s" Foreground="#6B6F76" '
                  u'FontSize="12" Margin="8,0,0,0"/></Grid></ListBoxItem>'
                  % (i, D.esc(number), D.esc(name), _count(n, u"%d view", u"%d views") if n else u"empty")
                  for i, (_, number, name, n) in enumerate(state.sheets)]
        self.words = [(u"%s %s" % (x[1], x[2])).lower() for x in state.sheets]
        cap = u'<TextBlock Text="%s" ' + CAPS + u' Margin="0,0,0,8"/>'
        body = (u'<Grid><Grid.ColumnDefinitions><ColumnDefinition Width="190"/><ColumnDefinition Width="*"/><ColumnDefinition Width="310"/>'
                u'</Grid.ColumnDefinitions><StackPanel Margin="0,0,20,0">%s%s<TextBlock Text="A door or wall shows here once its '
                u'details are built." Foreground="#6B6F76" FontSize="12" TextWrapping="Wrap" Margin="0,8,0,0"/></StackPanel>'
                u'<StackPanel Grid.Column="1" Margin="0,0,20,0">%s%s</StackPanel><StackPanel Grid.Column="2">%s'
                u'<TextBox x:Name="search_tb" Margin="0,0,0,8" ToolTip="Search by number or name"/>%s%s'
                u'<StackPanel x:Name="notes_sp">%s</StackPanel></StackPanel></Grid>' % (
                    cap % D.esc(D.spaced(u"Door or wall")), _list(u"sets_lb", False, sets, 380),
                    cap % D.esc(D.spaced(u"Details")), _list(u"views_lb", True, views, 440),
                    cap % D.esc(D.spaced(u"Sheet \u00b7 type to search")), _list(u"sheets_lb", False, sheets, 200),
                    u'<TextBlock Text="%s" %s Margin="0,16,0,8"/>' % (D.esc(D.spaced(u"Keynotes")), CAPS), self._notes())
                ).replace(u"@ACCENT@", D.ui.MATERIALS["sheets"])
        D.PocheWindow.__init__(self, u"Which details do you need?", body,
                               [(u"again_b", u"Look again", u"secondary"), (u"go_b", u"Check the notes", u"primary")],
                               message=u"Poch\u00e9 makes the views, places the details and keynotes, and puts them on your sheet.",
                               eyebrow=EYE, width=1020, foot=u"Adding notes updates the keynote file. The rest waits until you press Make them.")
        for i, item in enumerate(self.views_lb.Items):
            title = s[u"views"][i][u"title"]
            item.IsEnabled = title not in state.stops
            item.IsSelected = title in state.ticked and item.IsEnabled
        self.sets_lb.SelectedIndex = state.sets.index(s)
        self.search_tb.Text = state.search
        self._filter()
        for i, x in enumerate(state.sheets):
            if x[0] == state.sheet:
                self.sheets_lb.SelectedIndex = i
                self.sheets_lb.ScrollIntoView(self.sheets_lb.SelectedItem)
        self.search_tb.TextChanged += self._filter
        self.sets_lb.SelectionChanged += self._other_set
        self.views_lb.SelectionChanged += self._ready
        self.sheets_lb.SelectionChanged += self._ready
        self.again_b.Click += lambda a, b: self._leave(LOOK)
        self.go_b.Click += lambda a, b: self.accept()
        self._ready()

    def _notes(self):
        found, new = [sum(1 for x in self.state.matches.values() if x.state == k) for k in (P.FOUND, P.MISSING)]
        out = _line(u"#9FB8A3", _count(found, u"%d note is in this project", u"%d notes are in this project"))
        if new:
            out += _line(u"#E0960F", _count(new, u"%d note is new here", u"%d notes are new here"),
                         u"You check the words next, then Poch\u00e9 adds them to the keynote file.")
        return out

    def _filter(self, sender=None, args=None):
        from System.Windows import Visibility
        asked = self.search_tb.Text.lower().split()
        for it in self.sheets_lb.Items:
            it.Visibility = Visibility.Visible if all(w in self.words[int(it.Tag)] for w in asked) else Visibility.Collapsed

    def _keep(self):
        s, views = self.state, self.state.set[u"views"]
        s.ticked = [views[int(it.Tag)][u"title"] for it in self.views_lb.Items if it.IsSelected]
        it = self.sheets_lb.SelectedItem
        s.sheet = s.sheets[int(it.Tag)][0] if it is not None else None
        s.search = self.search_tb.Text

    def _ready(self, sender=None, args=None):
        self._keep()
        self.go_b.IsEnabled = bool(self.state.views()) and self.state.sheet is not None

    def _leave(self, what):
        self._keep()
        self.done(what)

    def _other_set(self, sender=None, args=None):
        it = self.sets_lb.SelectedItem
        if it is not None and self.state.sets[int(it.Tag)] is not self.state.set:
            self._keep()
            self.state.open(self.state.sets[int(it.Tag)])
            self.done(SET)

    def accept(self):
        if self.go_b.IsEnabled:
            self._leave(GO)


def pick(state):
    w = _Pick(state)
    w.ShowDialog()
    return w.result


# ---- what the notes say ------------------------------------------------------------------------
TICK = (u'<Style x:Key="Tick" TargetType="CheckBox"><Setter Property="Cursor" Value="Hand"/><Setter Property="Template"><Setter.Value>'
        u'<ControlTemplate TargetType="CheckBox"><Border Background="Transparent" Padding="0,10,14,10"><Border x:Name="box" Width="17" Height="17" '
        u'CornerRadius="4" BorderThickness="1" BorderBrush="#C9C2B6" Background="#FFFFFF"><Path x:Name="tick" Data="M3,7.5 L6.2,10.7 L12,4.5" '
        u'Stroke="#FFFFFF" StrokeThickness="1.8" Visibility="Collapsed"/></Border></Border><ControlTemplate.Triggers>'
        u'<Trigger Property="IsMouseOver" Value="True"><Setter TargetName="box" Property="BorderBrush" Value="@ACCENT@"/></Trigger>'
        u'<Trigger Property="IsKeyboardFocused" Value="True"><Setter TargetName="box" Property="BorderBrush" Value="@ACCENT@"/></Trigger>'
        u'<Trigger Property="IsChecked" Value="True"><Setter TargetName="box" Property="Background" Value="@ACCENT@"/>'
        u'<Setter TargetName="box" Property="BorderBrush" Value="@ACCENT@"/><Setter TargetName="tick" Property="Visibility" Value="Visible"/>'
        u'</Trigger></ControlTemplate.Triggers></ControlTemplate></Setter.Value></Setter></Style>')


class _Words(D.PocheWindow):
    def __init__(self, state, table, alone):
        self.state, self.table, self.keys = state, table, P.keys_of(state.views())
        self.alone = alone                                           # only the notes: nothing is drawn after this
        where = dict((k, []) for k in self.keys)
        for v in state.views():
            for k in P.keys_of([v]):
                where[k].append(v[u"title"])
        rows, self.offers = [], []
        for i, k in enumerate(self.keys):
            links = u""
            near = [(u"Use %s: %s" % x, x[1]) for x in state.matches[k].near]
            for say, text in near:
                links += (u'<Button x:Name="o%d_b" Content="%s" Style="{StaticResource Link}" HorizontalAlignment="Left" Margin="2,4,0,0"/>'
                          % (len(self.offers), D.esc(say)))
                self.offers.append((i, text))
            rows.append(
                u'<Grid Margin="0,0,8,12"><Grid.ColumnDefinitions><ColumnDefinition Width="Auto"/><ColumnDefinition Width="86"/><ColumnDefinition Width="*"/>'
                u'<ColumnDefinition Width="190"/></Grid.ColumnDefinitions><CheckBox x:Name="k%d_cb" Style="{StaticResource Tick}" VerticalAlignment="Top" '
                u'ToolTip="Untick to leave this note off"/><TextBlock x:Name="c%d_t" Grid.Column="1" Margin="0,9,0,0"/><StackPanel Grid.Column="2">'
                u'<TextBox x:Name="w%d_tb"/>%s</StackPanel><TextBlock Grid.Column="3" Text="%s" Foreground="#5D6168" FontSize="12" '
                u'TextWrapping="Wrap" Margin="14,10,0,0"/></Grid>' % (i, i, i, links, D.esc(u", ".join(where[k]))))
        body = (u'<StackPanel><StackPanel.Resources>%s</StackPanel.Resources><Grid Margin="0,0,0,12"><Grid.ColumnDefinitions>'
                u'<ColumnDefinition Width="Auto"/><ColumnDefinition Width="*"/></Grid.ColumnDefinitions><CheckBox x:Name="lock_cb" '
                u'Style="{StaticResource Tick}" VerticalAlignment="Top"/><TextBlock x:Name="lock_t" Grid.Column="1" Margin="0,9,0,0" '
                u'TextWrapping="Wrap"/></Grid><ScrollViewer MaxHeight="430" VerticalScrollBarVisibility="Auto"><ScrollViewer.Resources>'
                u'<Style TargetType="ScrollBar" BasedOn="{StaticResource Thin}"/></ScrollViewer.Resources><StackPanel>%s</StackPanel>'
                u'</ScrollViewer></StackPanel>'
                % (TICK.replace(u"@ACCENT@", D.ui.MATERIALS["sheets"]), u"".join(rows)))
        D.PocheWindow.__init__(self, u"What will the notes say?", body,
                               [(u"back_b", u"Close" if alone else u"Back", u"secondary"), (u"skip_b", u"Go on without the new ones", u"secondary"),
                                (u"go_b", u"Show preview", u"primary")],
                               message=u"Untick the notes you don't want, and change any words. A note that says the same as one in "
                                       u"this project gets its code.",
                               eyebrow=EYE, width=960, foot=u"You see where each new note goes before it is saved.")
        self.boxes = [getattr(self, "w%d_tb" % i) for i in range(len(self.keys))]
        self.ticks = [getattr(self, "k%d_cb" % i) for i in range(len(self.keys))]
        self.lock_cb.IsChecked = state.locked
        self.lock_cb.Click += self._look
        for box, tick, k in zip(self.boxes, self.ticks, self.keys):
            box.Text, tick.IsChecked = state.matches[k].text, state.matches[k].state != P.OFF
            tick.Click += self._look
            box.TextChanged += self._look
        for n, (i, text) in enumerate(self.offers):
            getattr(self, "o%d_b" % n).Click += lambda a, b, i=i, text=text: self._use(i, text)
        self.back_b.Click += lambda a, b: self._leave(BACK)
        self.skip_b.Click += lambda a, b: self._leave(GO)
        self.go_b.Click += lambda a, b: self.accept()
        self._look()

    def _use(self, i, text):
        self.boxes[i].Text, self.ticks[i].IsChecked = text, True
        self._look()

    def _look(self, sender=None, args=None):
        """the code of each note as it reads now, and what the button will do."""
        from System.Windows import Visibility
        new, locked = set(), self.lock_cb.IsChecked == True              # noqa: E712
        self.lock_t.Text = u"Use this project's keynotes, never write to them. " + (
            u"A note that isn't there is left out." if locked else u"This is off: Poch\u00e9 may add new notes to the keynote file.")
        for i, box in enumerate(self.boxes):
            wanted = self.ticks[i].IsChecked == True                 # noqa: E712   (a .NET value that can also be empty)
            code, words = (P.code_for(box.Text, self.table), P.plain(box.Text)) if wanted else (None, u"")
            box.Opacity = 1.0 if wanted else 0.45
            getattr(self, "c%d_t" % i).Text = code or ((u"Not there" if locked else u"New") if words else u"Left off")
            if words and not code:
                new.add(words)
        self.new = 0 if locked else len(new)
        self.go_b.Content = _count(self.new, u"Add %d note", u"Add %d notes") if self.new else u"Done" if self.alone else u"Show preview"
        self.skip_b.Visibility = Visibility.Visible if self.new and not self.alone else Visibility.Collapsed

    def _leave(self, what):
        self.state.locked = self.lock_cb.IsChecked == True               # noqa: E712
        self.state.words = dict((k, box.Text) for k, box in zip(self.keys, self.boxes))
        self.state.ticks = dict((k, tick.IsChecked == True and bool(P.plain(box.Text)))      # noqa: E712
                                for k, tick, box in zip(self.keys, self.ticks, self.boxes))
        self.done(what)

    def accept(self):
        self._leave(ADD if self.new else GO)


def words(state, table, alone=False):
    w = _Words(state, table, alone)
    w.ShowDialog()
    return w.result


# ---- the preview -----------------------------------------------------------------------------
def left_out(plan, most=None):
    """["note: why"] for the keynotes that can't be placed."""
    out = []
    bare = [text for _, text, said in plan.why if any(u"no part" in x for x in said) and any(u"isn't loaded" in x for x in said)]
    if bare:
        out.append(u"No part of their own to point at: %s" % u"; ".join(bare))
    for _, text, said in plan.why:
        if text in bare:
            continue
        line = u"%s: %s" % (text, u" ".join(x for x in said if u"no part" not in x))
        if line not in out:
            out.append(line)
    return out if most is None or len(out) <= most else out[:most] + [u"and %d more" % (len(out) - most)]


class _Preview(D.PocheWindow):
    def __init__(self, plan, sheet, report, here):
        tags = plan.tag_count()
        lines = [(len(plan.fresh()), u"drafting view, set to Fine", u"drafting views, set to Fine"),
                 (len(plan.fresh()), u"detail placed", u"details placed, one in each view"),
                 (len(plan.old), u"detail that is there moves", u"details that are there move"),
                 (1 if plan.old and plan.list_spot and not plan.list_new else 0, u"keynote list moves beside them", u""),
                 (tags, u"keynote, grey", u"keynotes, grey"),
                 (1 if (tags or plan.old) and plan.list_new else 0, u"keynote list for this sheet", u"")]
        if here:
            lines = [(tags, u"keynote, on its own part or on a keynote point", u"keynotes, each on its own part or on a keynote point"),
                     (plan.updated, u"blank box from an earlier run goes", u"blank boxes from earlier runs go"),
                     (plan.again, u"keynote gets its lost code back", u"keynotes get their lost codes back"),
                     (plan.there, u"keynote is there already, and stays", u"keynotes are there already, and stay")]
        lines.append((plan.breaks, u"break line, on a cut end", u"break lines, one on each cut end"))
        lines.append((plan.recoded, u"part gets this project's code", u"parts get this project's codes"))
        side = u"".join(u'<Grid Margin="0,0,0,10"><Grid.ColumnDefinitions><ColumnDefinition Width="38"/><ColumnDefinition Width="*"/>'
                        u'</Grid.ColumnDefinitions><TextBlock Text="%d" FontSize="19"/><TextBlock Grid.Column="1" Text="%s" '
                        u'TextWrapping="Wrap" VerticalAlignment="Center"/></Grid>' % (n, one if n == 1 else many)
                        for n, one, many in lines if n)
        left, warn = sum(1 for m in plan.matches.values() if m.state == P.MISSING), list(plan.absent)
        if plan.why:
            warn.append(_count(len(plan.why), u"%d keynote is left out.\n", u"%d keynotes are left out.\n") + u"\n".join(left_out(plan, 4)) +
                        (u"\nAll of it is in %s" % report if report else u""))
        if left:
            warn.append(_count(left, u"%d note isn't in the keynote file, so it is left out.",
                               u"%d notes aren't in the keynote file, so they are left out.") + u"\n" + u"\n".join(
                                   sorted(m.text for m in plan.matches.values() if m.state == P.MISSING)[:6]))
        off = [] if here else plan.beside()
        warn += plan.notes
        if here and here.notes:
            warn += here.notes
        if off:
            warn.append(u"No room on the sheet: %s. Poch\u00e9 puts it to the right of the sheet, for you to move." % u", ".join(off))
        side += u"".join(u'<Border BorderBrush="#E0960F" BorderThickness="1" CornerRadius="8" Padding="11,8" Margin="0,4,0,6">'
                         u'<TextBlock Text="%s" TextWrapping="Wrap" FontSize="12"/></Border>' % D.esc(w) for w in warn)
        body = (u'<Grid><Grid.ColumnDefinitions><ColumnDefinition Width="Auto"/><ColumnDefinition Width="*"/></Grid.ColumnDefinitions>'
                u'%s<ScrollViewer Grid.Column="1" MaxHeight="500" VerticalScrollBarVisibility="Auto"><ScrollViewer.Resources><Style TargetType="ScrollBar" '
                u'BasedOn="{StaticResource Thin}"/></ScrollViewer.Resources><StackPanel Margin="24,0,6,0"><TextBlock Text="%s" %s '
                u'Margin="0,0,0,12"/>%s</StackPanel></ScrollViewer></Grid>'
                % (sheet_xaml(plan, bool(tags or plan.old)), D.esc(D.spaced(u"Poch\u00e9 will make")), CAPS, side))
        D.PocheWindow.__init__(self, u"Keynotes for %s" % here.view if here else u"Sheet %s, before you make it" % sheet, body,
                               [(u"back_b", u"Back", u"secondary"), (u"make_b", u"Place them" if here else u"Make them", u"primary")],
                               message=u"The picture shows where each one goes. Your view and sheet stay as they are." if here else
                               u"Dashed boxes are already on the sheet. You can move anything in Revit afterwards.",
                               eyebrow=EYE, width=1080, foot=u"One undo takes it all back.")
        self.back_b.Click += self._cancel
        self.make_b.Click += lambda a, b: self.done(True)
        self.make_b.IsEnabled = bool(tags or plan.updated or plan.again or plan.recoded) or not here

    def accept(self):
        if self.make_b.IsEnabled:
            self.done(True)


class Here(object):
    """for a detail that is placed already: the name of its view, and what else to say."""
    def __init__(self, view, notes=()):
        self.view, self.notes = view, list(notes)


def preview(plan, sheet, report=None, here=None):
    """report: the file that holds every reason. here: a Here, or None for a new sheet."""
    w = _Preview(plan, sheet, report, here)
    w.ShowDialog()
    return w.result is True
