# -*- coding: utf-8 -*-
"""The Keynotes window: the project's notes in the middle, its titles on the left, the note you open on the right.

It only shows and changes a Desk (lib/poche_keynotes_desk.py). It never writes a file and never touches the model: it
closes with SAVE, and the button does the rest, so nothing of Revit's can hide behind it. The same Desk can be opened
again with every change still in it.

    show(desk, about, target, ...) -> (SAVE | FILES | SELECT | None, also write and reload the text file)

With SELECT, desk.lost is the code whose tags the person wants to see in Revit.
"""
import poche_dialogs as D
import poche_keynotes as K
import poche_keynotes_desk as N

SAVE, FILES, SELECT = u"save", u"files", u"select"
CLOSE, FAULTS, SECTIONS = 5, 4, 8                       # how many close notes, faults and sections have a place

CODE = u"The next free code. You can type your own, such as GL or AHU."
LOOK = u"""
<Style x:Key="Small" TargetType="TextBlock"><Setter Property="Foreground" Value="#5D6168"/><Setter Property="FontSize" Value="12"/>
  <Setter Property="TextWrapping" Value="Wrap"/></Style>
<Style x:Key="Dot" TargetType="TextBlock"><Setter Property="Text" Value="&#x25CF;"/><Setter Property="FontSize" Value="9"/>
  <Setter Property="Foreground" Value="#C9C4BB"/><Setter Property="Margin" Value="0,4,7,0"/><Setter Property="VerticalAlignment" Value="Top"/>
  <Style.Triggers>
    <Trigger Property="Tag" Value="ok"><Setter Property="Foreground" Value="#9FB8A3"/></Trigger>
    <Trigger Property="Tag" Value="check"><Setter Property="Foreground" Value="#E0960F"/></Trigger>
    <Trigger Property="Tag" Value="stop"><Setter Property="Foreground" Value="#1B2430"/></Trigger>
    <Trigger Property="Tag" Value="changed"><Setter Property="Foreground" Value="@ACCENT@"/></Trigger>
  </Style.Triggers></Style>
<Style x:Key="Area" TargetType="TextBox"><Setter Property="Foreground" Value="#1B2430"/><Setter Property="CaretBrush" Value="#1B2430"/>
  <Setter Property="Template"><Setter.Value><ControlTemplate TargetType="TextBox">
    <Border x:Name="b" Background="#FFFFFF" BorderBrush="#D6D0C6" BorderThickness="1" CornerRadius="8" Padding="8,7">
      <ScrollViewer x:Name="PART_ContentHost"/></Border>
    <ControlTemplate.Triggers>
      <Trigger Property="IsKeyboardFocused" Value="True"><Setter TargetName="b" Property="BorderBrush" Value="@ACCENT@"/></Trigger>
      <Trigger Property="IsEnabled" Value="False"><Setter TargetName="b" Property="Background" Value="#F0EBE3"/></Trigger>
    </ControlTemplate.Triggers></ControlTemplate></Setter.Value></Setter></Style>
<Style x:Key="Quiet" TargetType="Button" BasedOn="{StaticResource Link}"><Setter Property="FontSize" Value="12"/>
  <Setter Property="Foreground" Value="#1B2430"/><Setter Property="HorizontalAlignment" Value="Left"/></Style>
<Style TargetType="ComboBoxItem"><Setter Property="FocusVisualStyle" Value="{x:Null}"/>
  <Setter Property="Template"><Setter.Value><ControlTemplate TargetType="ComboBoxItem">
    <Border x:Name="b" Background="Transparent" CornerRadius="6" Padding="9,6"><ContentPresenter/></Border>
    <ControlTemplate.Triggers>
      <Trigger Property="IsHighlighted" Value="True"><Setter TargetName="b" Property="Background" Value="#F3ECE3"/></Trigger>
    </ControlTemplate.Triggers></ControlTemplate></Setter.Value></Setter></Style>
<Style TargetType="ComboBox"><Setter Property="Foreground" Value="#1B2430"/><Setter Property="FocusVisualStyle" Value="{x:Null}"/>
  <Setter Property="MaxDropDownHeight" Value="380"/><Setter Property="MinHeight" Value="34"/>
  <Setter Property="Template"><Setter.Value><ControlTemplate TargetType="ComboBox"><Grid>
    <ToggleButton Focusable="False" ClickMode="Press" Cursor="Hand"
        IsChecked="{Binding IsDropDownOpen, Mode=TwoWay, RelativeSource={RelativeSource TemplatedParent}}">
      <ToggleButton.Template><ControlTemplate TargetType="ToggleButton">
        <Border x:Name="tb" Background="#FFFFFF" BorderBrush="#D6D0C6" BorderThickness="1" CornerRadius="8">
          <Path Data="M0,0 L4,4 L8,0" Stroke="#8A8E95" StrokeThickness="1.3" HorizontalAlignment="Right" VerticalAlignment="Center" Margin="0,0,11,0"/></Border>
        <ControlTemplate.Triggers><Trigger Property="IsMouseOver" Value="True"><Setter TargetName="tb" Property="BorderBrush" Value="#BDB6AA"/></Trigger>
        </ControlTemplate.Triggers></ControlTemplate></ToggleButton.Template></ToggleButton>
    <TextBlock Text="{Binding SelectionBoxItem, RelativeSource={RelativeSource TemplatedParent}}" TextWrapping="Wrap" Margin="11,8,28,8"
        VerticalAlignment="Center" IsHitTestVisible="False"/>
    <Popup x:Name="PART_Popup" Placement="Bottom" AllowsTransparency="True" Focusable="False"
        IsOpen="{Binding IsDropDownOpen, RelativeSource={RelativeSource TemplatedParent}}">
      <Border Background="#FFFDF9" BorderBrush="#D6D0C6" BorderThickness="1" CornerRadius="8" Padding="4" Margin="0,3,0,0"
          MinWidth="{Binding ActualWidth, RelativeSource={RelativeSource TemplatedParent}}"
          MaxHeight="{Binding MaxDropDownHeight, RelativeSource={RelativeSource TemplatedParent}}">
        <ScrollViewer VerticalScrollBarVisibility="Auto"><ItemsPresenter/></ScrollViewer></Border></Popup></Grid>
    <ControlTemplate.Triggers><Trigger Property="IsEnabled" Value="False"><Setter Property="Opacity" Value="0.55"/></Trigger>
    </ControlTemplate.Triggers></ControlTemplate></Setter.Value></Setter></Style>
<Style TargetType="ScrollBar" BasedOn="{StaticResource Thin}"/>
"""

ITEM = u"""<ListBox.ItemContainerStyle><Style TargetType="ListBoxItem">
  <Setter Property="FocusVisualStyle" Value="{x:Null}"/><Setter Property="Cursor" Value="Hand"/><Setter Property="Foreground" Value="#1B2430"/>
  <Setter Property="HorizontalContentAlignment" Value="Stretch"/>
  <Setter Property="Template"><Setter.Value><ControlTemplate TargetType="ListBoxItem">
    <Border x:Name="bd" Background="Transparent" CornerRadius="6" Padding="0,@PAD@,8,@PAD@"><Grid>
      <Grid.ColumnDefinitions><ColumnDefinition Width="Auto"/><ColumnDefinition Width="*"/></Grid.ColumnDefinitions>
      <Rectangle x:Name="bar" Width="3" Margin="0,0,9,0" Fill="Transparent"/><ContentPresenter Grid.Column="1"/></Grid></Border>
    <ControlTemplate.Triggers>
      <Trigger Property="IsMouseOver" Value="True"><Setter TargetName="bd" Property="Background" Value="#F3EFE8"/></Trigger>
      <Trigger Property="IsSelected" Value="True"><Setter TargetName="bd" Property="Background" Value="#F3ECE3"/>
        <Setter TargetName="bar" Property="Fill" Value="@ACCENT@"/></Trigger>
    </ControlTemplate.Triggers></ControlTemplate></Setter.Value></Setter>
  <Style.Triggers><DataTrigger Binding="{Binding Kind}" Value="head"><Setter Property="IsHitTestVisible" Value="False"/>
    <Setter Property="Focusable" Value="False"/></DataTrigger></Style.Triggers>
</Style></ListBox.ItemContainerStyle>"""

SIDE = u"""<DataTemplate><Grid><Grid.ColumnDefinitions><ColumnDefinition Width="*"/><ColumnDefinition Width="Auto"/></Grid.ColumnDefinitions>
  <TextBlock x:Name="t" Text="{Binding Text}" TextWrapping="Wrap" FontSize="12.5" Foreground="#5D6168" Margin="8,0,0,0"/>
  <TextBlock Grid.Column="1" Text="{Binding State}" FontSize="12" Foreground="#8A8E95" Margin="8,0,0,0"/></Grid>
  <DataTemplate.Triggers><DataTrigger Binding="{Binding Kind}" Value="sec"><Setter TargetName="t" Property="FontSize" Value="13.5"/>
    <Setter TargetName="t" Property="Foreground" Value="#1B2430"/><Setter TargetName="t" Property="FontWeight" Value="Medium"/>
    <Setter TargetName="t" Property="Margin" Value="0,5,0,0"/></DataTrigger></DataTemplate.Triggers></DataTemplate>"""

NOTE = u"""<DataTemplate><Grid><Grid.ColumnDefinitions><ColumnDefinition Width="78"/><ColumnDefinition Width="*"/><ColumnDefinition Width="92"/></Grid.ColumnDefinitions>
  <TextBlock x:Name="c" Text="{Binding Code}" Typography.NumeralAlignment="Tabular" TextTrimming="CharacterEllipsis"/>
  <TextBlock x:Name="t" Grid.Column="1" Text="{Binding Text}" TextWrapping="Wrap" MaxHeight="68" TextTrimming="CharacterEllipsis" Margin="8,0,12,0"/>
  <StackPanel x:Name="s" Grid.Column="2" Orientation="Horizontal"><TextBlock x:Name="d" Style="{StaticResource Dot}" Tag="{Binding Mark}"/>
    <TextBlock Text="{Binding State}" FontSize="12" Foreground="#5D6168"/></StackPanel></Grid>
  <DataTemplate.Triggers>
    <DataTrigger Binding="{Binding Kind}" Value="head"><Setter TargetName="c" Property="Visibility" Value="Collapsed"/>
      <Setter TargetName="s" Property="Visibility" Value="Collapsed"/><Setter TargetName="t" Property="Grid.Column" Value="0"/>
      <Setter TargetName="t" Property="Grid.ColumnSpan" Value="3"/><Setter TargetName="t" Property="Foreground" Value="#6B6F76"/>
      <Setter TargetName="t" Property="FontWeight" Value="Medium"/><Setter TargetName="t" Property="Margin" Value="0,8,0,0"/></DataTrigger>
    <DataTrigger Binding="{Binding Kind}" Value="page"><Setter TargetName="t" Property="Grid.Column" Value="0"/>
      <Setter TargetName="t" Property="Grid.ColumnSpan" Value="2"/><Setter TargetName="t" Property="Margin" Value="0,0,12,0"/></DataTrigger>
    <DataTrigger Binding="{Binding Mark}" Value="gone"><Setter TargetName="t" Property="TextDecorations" Value="Strikethrough"/>
      <Setter TargetName="t" Property="Foreground" Value="#8A8E95"/></DataTrigger>
  </DataTemplate.Triggers></DataTemplate>"""

DIFF = u"""<DataTemplate><Grid Margin="0,8,8,8"><Grid.ColumnDefinitions><ColumnDefinition Width="150"/><ColumnDefinition Width="90"/><ColumnDefinition Width="*"/></Grid.ColumnDefinitions>
  <TextBlock Text="{Binding State}" Foreground="#5D6168" TextWrapping="Wrap"/><TextBlock Grid.Column="1" Text="{Binding Code}"/>
  <StackPanel Grid.Column="2"><TextBlock x:Name="w" Text="{Binding Mark}" TextWrapping="Wrap" Foreground="#8A8E95" TextDecorations="Strikethrough"/>
    <TextBlock x:Name="t" Text="{Binding Text}" TextWrapping="Wrap"/></StackPanel></Grid>
  <DataTemplate.Triggers><DataTrigger Binding="{Binding Mark}" Value=""><Setter TargetName="w" Property="Visibility" Value="Collapsed"/></DataTrigger>
    <DataTrigger Binding="{Binding Text}" Value=""><Setter TargetName="t" Property="Visibility" Value="Collapsed"/></DataTrigger></DataTemplate.Triggers></DataTemplate>"""


def _list(name, template, pad):
    return (u'<ListBox x:Name="%s" BorderThickness="0" Background="Transparent" HorizontalContentAlignment="Stretch" '
            u'ScrollViewer.HorizontalScrollBarVisibility="Disabled" VirtualizingPanel.IsVirtualizing="True" '
            u'VirtualizingPanel.VirtualizationMode="Recycling" VirtualizingPanel.ScrollUnit="Pixel">%s'
            u'<ListBox.ItemTemplate>%s</ListBox.ItemTemplate></ListBox>'
            % (name, ITEM.replace(u"@PAD@", u"%d" % pad), template))


def _label(text, extra=u""):
    return u'<TextBlock Text="%s" Style="{StaticResource Small}" Margin="2,0,0,4" %s/>' % (D.esc(text), extra)


def _filter(name, text, column):
    return u'<StackPanel Grid.Column="%d" Margin="0,0,%d,0">%s<ComboBox x:Name="%s"/></StackPanel>' % (
        column, 0 if column == 1 else 8, _label(text), name)


def body(height):
    chips = u"".join(u'<Button x:Name="%s_b" Content="%s" Style="{StaticResource Chip}"/>' % x for x in (
        (u"all", u"All"), (u"fix", u"To fix"), (u"spell", u"Spelling"), (u"unused", u"Not used"),
        (u"lost", u"Tags with no note"), (u"finish", u"Finishes to add"), (u"chg", u"Changed"), (u"page", u"From your page")))
    sections = u"".join(u'<Button x:Name="section_%d" Style="{StaticResource Chip}"/>' % i for i in range(SECTIONS))
    faults = u"".join(
        u'<Grid x:Name="fault_%d" Margin="0,0,0,5"><Grid.ColumnDefinitions><ColumnDefinition Width="Auto"/><ColumnDefinition Width="*"/>'
        u'<ColumnDefinition Width="Auto"/></Grid.ColumnDefinitions><TextBlock x:Name="fault_d_%d" Style="{StaticResource Dot}"/>'
        u'<StackPanel Grid.Column="1"><TextBlock x:Name="fault_t_%d" TextWrapping="Wrap" FontSize="12.5"/>'
        u'<Button x:Name="fault_k_%d" Content="Add to known words" Style="{StaticResource Quiet}" Margin="0,1,0,3"/></StackPanel>'
        u'<Button x:Name="fault_f_%d" Grid.Column="2" Content="Fix" Style="{StaticResource Quiet}" Margin="10,0,0,0"/></Grid>'
        % (i, i, i, i, i) for i in range(FAULTS))
    near = u"".join(
        u'<StackPanel x:Name="near_%d" Margin="0,0,0,12"><TextBlock x:Name="near_t_%d" TextWrapping="Wrap"/>'
        u'<TextBlock x:Name="near_s_%d" Style="{StaticResource Small}" Margin="0,1,0,3"/><StackPanel Orientation="Horizontal">'
        u'<Button x:Name="near_o_%d" Content="Open it" Style="{StaticResource Quiet}"/>'
        u'<Button x:Name="near_u_%d" Content="Use this wording" Style="{StaticResource Quiet}"/></StackPanel></StackPanel>'
        % (i, i, i, i, i) for i in range(CLOSE))
    return (
        u'<Grid Height="%d"><Grid.Resources>%s</Grid.Resources>'
        u'<Grid x:Name="desk_g"><Grid.ColumnDefinitions><ColumnDefinition Width="216"/><ColumnDefinition Width="*"/>'
        u'<ColumnDefinition Width="350"/></Grid.ColumnDefinitions>%s'
        # the list
        u'<Grid Grid.Column="1" Margin="18,0"><Grid.RowDefinitions><RowDefinition Height="Auto"/><RowDefinition Height="Auto"/>'
        u'<RowDefinition Height="Auto"/><RowDefinition Height="Auto"/><RowDefinition Height="*"/></Grid.RowDefinitions>'
        u'<Grid><Grid.ColumnDefinitions><ColumnDefinition Width="*"/><ColumnDefinition Width="Auto"/></Grid.ColumnDefinitions>'
        u'<TextBox x:Name="search_tb"/><TextBlock x:Name="hint_tb" Text="Search by word, meaning or code" Foreground="#A4A7AC" '
        u'Margin="13,0,0,0" VerticalAlignment="Center" IsHitTestVisible="False"/>'
        u'<Button x:Name="new_b" Grid.Column="1" Content="Write a note" Style="{StaticResource Secondary}"/></Grid>'
        u'<Grid Grid.Row="1" Margin="0,10,0,10"><Grid.ColumnDefinitions><ColumnDefinition Width="*"/><ColumnDefinition Width="*"/>'
        u'</Grid.ColumnDefinitions>%s%s</Grid>'
        u'<WrapPanel Grid.Row="2">%s</WrapPanel>'
        u'<StackPanel Grid.Row="3" Orientation="Horizontal" Margin="2,0,0,6"><TextBlock x:Name="sum_tb" Style="{StaticResource Small}" Margin="0,0,12,0"/>'
        u'<Button x:Name="every_b" Style="{StaticResource Quiet}" Margin="0,0,12,0"/>'
        u'<Button x:Name="clear_b" Content="Clear filters" Style="{StaticResource Quiet}"/></StackPanel>'
        u'<Border Grid.Row="4" Background="#FFFDF9" BorderBrush="#E6E0D7" BorderThickness="1" CornerRadius="10" Padding="5">%s</Border></Grid>'
        # the note
        u'<ScrollViewer Grid.Column="2" VerticalScrollBarVisibility="Auto"><Grid Margin="0,0,8,0">'
        u'<TextBlock x:Name="none_tb" Text="Choose a note to change it, or write a new one." Style="{StaticResource Small}" Margin="2,8,0,0"/>'
        u'<StackPanel x:Name="lost_p"><TextBlock x:Name="lost_t" FontFamily="Jost, Segoe UI" FontSize="17" FontWeight="Medium" Margin="2,0,0,10"/>'
        u'<TextBlock x:Name="lost_s" TextWrapping="Wrap" Margin="2,0,0,8"/><TextBlock x:Name="lost_w" Style="{StaticResource Small}" Margin="2,0,0,14"/>'
        u'<Button x:Name="fill_b" Content="Write this note" Style="{StaticResource Primary}" Margin="0,0,0,8"/>'
        u'<Button x:Name="tags_b" Style="{StaticResource Secondary}" Margin="0,0,0,10"/>'
        u'<TextBlock x:Name="lost_n" Style="{StaticResource Small}" Margin="2,0,0,0"/></StackPanel>'
        u'<StackPanel x:Name="edit_p"><TextBlock x:Name="what_tb" FontFamily="Jost, Segoe UI" FontSize="17" FontWeight="Medium" Margin="2,0,0,10"/>'
        u'<StackPanel x:Name="section_p">%s<WrapPanel Margin="0,0,0,4">%s</WrapPanel></StackPanel>'
        u'%s<ComboBox x:Name="group_cb" Margin="0,0,0,10"/>'
        u'%s<TextBox x:Name="code_tb" Style="{StaticResource Area}"/><TextBlock x:Name="code_s" Style="{StaticResource Small}" Margin="2,5,0,3"/>'
        u'<Button x:Name="code_u" Style="{StaticResource Quiet}" Margin="2,0,0,0"/><Border Height="8"/>'
        u'%s<TextBox x:Name="note_tb" Style="{StaticResource Area}" TextWrapping="Wrap" Height="104"/>'
        u'<TextBlock x:Name="where_tb" Style="{StaticResource Small}" Margin="2,7,0,10"/>%s'
        u'<Button x:Name="remove_b" Content="Remove this note" Style="{StaticResource Quiet}" Margin="0,4,0,0"/>'
        u'<Border BorderBrush="#E6E0D7" BorderThickness="0,1,0,0" Margin="0,14,0,10"/>'
        u'<TextBlock Text="Closest notes we already have" FontFamily="Jost, Segoe UI" FontSize="15" FontWeight="Medium" Margin="0,0,0,8"/>'
        u'<TextBlock x:Name="near_tb" Style="{StaticResource Small}"/>%s</StackPanel></Grid></ScrollViewer></Grid>'
        # what will change
        u'<Grid x:Name="review_g" Visibility="Collapsed"><Grid.RowDefinitions><RowDefinition Height="Auto"/><RowDefinition Height="*"/>'
        u'<RowDefinition Height="Auto"/></Grid.RowDefinitions><StackPanel Margin="0,0,0,10"><TextBlock Text="What will change" '
        u'FontFamily="Jost, Segoe UI" FontSize="18" FontWeight="Medium"/><TextBlock x:Name="review_tb" Style="{StaticResource Small}" Margin="0,3,0,0"/>'
        u'</StackPanel><Border Grid.Row="1" Background="#FFFDF9" BorderBrush="#E6E0D7" BorderThickness="1" CornerRadius="10" Padding="8">%s</Border>'
        u'<StackPanel Grid.Row="2" Margin="0,12,0,0"><CheckBox x:Name="text_ck" Foreground="#1B2430"/>'
        u'<TextBlock x:Name="stop_tb" Style="{StaticResource Small}" Margin="0,6,0,0"/></StackPanel></Grid></Grid>'
        % (height, LOOK, _list(u"side_lb", SIDE, 5),
           _filter(u"view_cb", u"Drawing type", 0), _filter(u"sheet_cb", u"Sheet", 1),
           chips, _list(u"list_lb", NOTE, 7), _label(u"Section"), sections, _label(u"Title"), _label(u"Code"), _label(u"Note"), faults, near,
           _list(u"diff_lb", DIFF, 0)))


def _room():
    """the size that fits on this screen: width and height of the middle part."""
    try:
        from System.Windows import SystemParameters
        area = SystemParameters.WorkArea
        return int(min(1240, area.Width - 60)), int(max(360, min(640, area.Height - 290)))
    except Exception:
        return 1160, 560


def _see(control, yes):
    from System.Windows import Visibility
    control.Visibility = Visibility.Visible if yes else Visibility.Collapsed


class _Keynotes(D.PocheWindow):
    def __init__(self, desk, about, target, habits, extra, review, library, must):
        self.library, self.must = library, must
        self.desk, self.target, self.habits, self.extra = desk, target, habits, extra
        self.reviewing, self._busy, self._recoded, self.behind = False, True, False, len(extra(desk))
        width, height = _room()
        links = (u'<Button x:Name="undo_b" Content="Undo" Style="{StaticResource Link}"/>'
                 u'<Button x:Name="how_b" Content="How notes are written here" Style="{StaticResource Link}"/>'
                 u'<Button x:Name="lib_b" Content="Finishes library" Style="{StaticResource Link}"/>'
                 u'<Button x:Name="file_b" Content="Use another file" Style="{StaticResource Link}"/>')
        D.PocheWindow.__init__(self, u"Project keynotes", body(height),
                               [(u"back_b", u"Close", u"secondary"), (u"save_b", u"Review and save", u"primary")],
                               message=about, eyebrow=u"Keynotes", section="sheets", width=width, links=links)
        from System import TimeSpan
        from System.Windows.Threading import DispatcherTimer
        self.timer = DispatcherTimer()
        self.timer.Interval = TimeSpan.FromSeconds(0.35)
        self.timer.Tick += self._typed
        self.view_cb.ItemsSource, self.sheet_cb.ItemsSource = desk.views(), desk.sheets()
        self.text_ck.IsChecked = True
        self._wire()
        self._fill_filters()
        self._busy = False
        self.relist()
        self.edit()
        if review:
            self._review(True)

    def _wire(self):
        self.side_lb.SelectionChanged += self._side
        self.list_lb.SelectionChanged += self._select
        self.search_tb.TextChanged += self._search
        self.note_tb.TextChanged += self._note
        for box, name in ((self.view_cb, "view"), (self.sheet_cb, "sheet")):
            box.SelectionChanged += self._filter(box, name)
        self.group_cb.SelectionChanged += self._move
        self.group_cb.DropDownClosed += self._no_title
        self.code_tb.TextChanged += self._code
        self.code_tb.LostFocus += self._code_done
        self.code_u.Click += self._use_code
        self.note_tb.LostFocus += self._note_done
        for i in range(SECTIONS):
            getattr(self, "section_%d" % i).Click += self._section(i)
        for button, what in self._chips():
            button.Click += self._show(what)
        self.clear_b.Click += self._clear
        self.every_b.Click += lambda s, a: self._titled() and self._do(self._all_finishes)
        self.fill_b.Click += self._write_lost
        self.tags_b.Click += self._see_tags
        self.lib_b.Click += self._library
        self.new_b.Click += self._new
        self.remove_b.Click += lambda s, a: self._do(self.desk.remove)
        self.undo_b.Click += lambda s, a: self._do(self.desk.undo)
        self.how_b.Click += self._how
        self.file_b.Click += self._files
        self.back_b.Click += self._back
        self.save_b.Click += self._save
        for i in range(FAULTS):
            getattr(self, "fault_f_%d" % i).Click += self._fix(i)
            getattr(self, "fault_k_%d" % i).Click += self._know(i)
        for i in range(CLOSE):
            getattr(self, "near_o_%d" % i).Click += self._near(i, False)
            getattr(self, "near_u_%d" % i).Click += self._near(i, True)

    def _chips(self):
        return ((self.all_b, N.ALL), (self.fix_b, N.FIX), (self.spell_b, N.SPELL), (self.unused_b, N.UNUSED), (self.lost_b, N.LOST),
                (self.finish_b, N.FINISH), (self.chg_b, N.CHANGED), (self.page_b, N.PAGE))

    # ---- show what the desk says ----
    def relist(self):
        """the list again, for new filters or another number of notes."""
        self._busy, desk = True, self.desk
        self.lines = desk.lines()
        self.list_lb.ItemsSource = self.lines
        here = [x for x in self.lines if x.Kind == u"note" and x.key is desk.open or x.Kind == u"lost" and x.key == desk.lost]
        if desk.show != N.LOST or not here:
            desk.lost = None
        self.list_lb.SelectedItem = here[0] if here else None
        if here:
            self.list_lb.ScrollIntoView(here[0])
        side = desk.side()
        self.side_lb.ItemsSource = side
        self.side_lb.SelectedItem = ([x for x in side if x.key == desk.group] or side)[0]
        n = len([x for x in self.lines if x.Kind != u"head"])
        soft = desk.shown()[1] if desk.search.strip() else 0
        few = {N.PAGE: u"Choose a note to add it to this project.", N.FINISH: u"Choose a finish to add it, with its own code.",
               N.LOST: u"%d to look at.%s" % (n, u" Poch\u00e9 couldn't read %d more tag%s." % (
                   desk.unread, u"" if desk.unread == 1 else u"s") if desk.unread else u"")}
        if desk.show == N.UNUSED and desk.unread:                    # a note could be on one of those
            few[N.UNUSED] = u"%d note%s, but Poch\u00e9 couldn't read %d tag%s. Check before you remove one." % (
                n, u"" if n == 1 else u"s", desk.unread, u"" if desk.unread == 1 else u"s")
        self.sum_tb.Text = few[desk.show] if desk.show in few else (
            u"%d note%s%s" % (n, u"" if n == 1 else u"s", u", %d by meaning or spelling" % soft if soft else u"")
            if n else u"Nothing here. Try other words, or clear the filters.")
        _see(self.clear_b, desk.filtered())
        _see(self.every_b, desk.show == N.FINISH and n > 1 and not desk.search.strip())
        self.every_b.Content = u"Add all %d" % n
        self._busy = False
        self._counts()

    def repaint(self):
        """the same list, with what changed in the open note."""
        self._busy, items = True, self.list_lb.SelectedItem
        for x in self.lines:
            if x.Kind == u"note":
                self.desk.line(x.key, x)
        self.list_lb.Items.Refresh()
        self.list_lb.SelectedItem = items
        self._busy = False
        self._counts()

    def _counts(self):
        desk, n = self.desk, len(self.desk.changes())
        self.fix_b.Content = u"To fix %d" % desk.to_fix()
        self.spell_b.Content = u"Spelling %d" % desk.to_spell()
        _see(self.spell_b, desk.to_spell() > 0 or desk.show == N.SPELL)
        for button, words, many, what in ((self.unused_b, u"Not used", desk.not_used(), N.UNUSED),
                                          (self.lost_b, u"Tags with no note", len(desk.missing()), N.LOST),
                                          (self.finish_b, u"Finishes to add", len(desk.to_add()), N.FINISH)):
            button.Content = u"%s %d" % (words, many)
            _see(button, many > 0 or desk.show == what)
        self.chg_b.Content = u"Changed %d" % n
        self.page_b.Content = u"From your page %d" % len(desk.page)
        _see(self.page_b, len(desk.page) > 0 or desk.show == N.PAGE)
        for button, what in self._chips():
            button.Tag = u"on" if desk.show == what else u""
        self.undo_b.IsEnabled = desk.can_undo() and not self.reviewing
        _see(self.undo_b, desk.can_undo() and not self.reviewing)
        self.save_b.IsEnabled = (n > 0 or self.behind > 0) if not self.reviewing else not desk.stopped()
        self.foot_tb.Text = u"" if self.reviewing else (
            u"%d change%s waiting. The %s is not touched yet." % (n, u"" if n == 1 else u"s", self.target) if n else
            u"The text file is behind the Excel by %d." % self.behind if self.behind else u"No changes")

    def edit(self):
        """the open note on the right."""
        r, self._busy = self.desk.open, True
        code = self.desk.lost if r is None else None
        _see(self.none_tb, r is None and code is None)
        _see(self.lost_p, code is not None)
        if code is not None:
            self.lost_t.Text = code or u"No code"
            self.lost_s.Text, self.lost_w.Text = self.desk.why_missing(code)[1], self.desk.places(code)
            _see(self.fill_b, bool(code))
            self.fill_b.Content = u"Bring it back" if self.desk.was_removed(code) else u"Write this note"
            self.tags_b.Content = u"Select the tag in Revit" if len(self.desk.uses[code]) == 1 else u"Select the tags in Revit"
            self.lost_n.Text = (u"The note gets the code %s, so the tags have a note after you save. " % code if code else u"") + (
                u"Selecting closes this window and opens the view of the first tag.")
        _see(self.edit_p, r is not None)
        if r is not None:
            new = self.desk.is_new(r)
            self.what_tb.Text = u"New note" if new else r.code
            self._titles(self.desk.section_of(r), r.under)
            self.code_tb.Text = r.code
            self.code_tb.IsEnabled = new
            self._offer(None)
            self.code_s.Text = CODE if new else u"The code stays, so tags keep their note."
            self.note_tb.Text = r.text
            self.note_tb.IsEnabled = self.group_cb.IsEnabled = self.section_p.IsEnabled = not r.gone
            self.where_tb.Text = self.desk.where(r)
            self.remove_b.Content = u"Bring it back" if r.gone else u"Remove this note"
        self._busy = False
        self.assist()

    def _titles(self, section, code=None):
        """the sections as buttons, and only the titles of this one in the list. Nothing is chosen without a code."""
        busy, self._busy = self._busy, True
        self.sections = self.desk.sections()[:SECTIONS]
        _see(self.section_p, len(self.sections) > 0)
        for i in range(SECTIONS):
            button = getattr(self, "section_%d" % i)
            _see(button, i < len(self.sections))
            if i < len(self.sections):
                button.Content = N.section_name(self.sections[i])
                button.Tag = u"on" if self.sections[i] is section else u""
        self.groups = self.desk.groups_in(section)
        self.group_cb.ItemsSource = [u"%s   %s" % (g.code, g.text) for g in self.groups]
        at = [i for i, g in enumerate(self.groups) if g.code == code]
        self.group_cb.SelectedIndex = at[0] if at else -1
        self._busy = busy

    def assist(self, typing=False):
        """faults and close notes, while typing too."""
        r = self.desk.open
        if r is None:
            return
        said = [] if r.gone else self.desk.faults.get(r, [])
        if typing:                                                   # not the word they are in the middle of
            said = [f for f in said if not (f.word and r.text.endswith(f.word))]
        self.said = said = said[:FAULTS]
        for i in range(FAULTS):
            fault = said[i] if i < len(said) else None
            _see(getattr(self, "fault_%d" % i), fault is not None or i == 0 and bool(r.text) and not r.gone)
            getattr(self, "fault_t_%d" % i).Text = fault.text if fault else u"No faults found"
            getattr(self, "fault_d_%d" % i).Tag = fault.level if fault else u"ok"
            _see(getattr(self, "fault_f_%d" % i), fault is not None and fault.fix is not None)
            _see(getattr(self, "fault_k_%d" % i), fault is not None and fault.word is not None)
        self.near = self.desk.nearest()[:CLOSE]
        self.near_tb.Text = u"" if self.near else (
            u"Nothing close. This looks like a new note." if r.text else u"Start typing, and close notes show here.")
        for i in range(CLOSE):
            hit = self.near[i] if i < len(self.near) else None
            _see(getattr(self, "near_%d" % i), hit is not None)
            if hit:
                getattr(self, "near_t_%d" % i).Text, getattr(self, "near_s_%d" % i).Text = hit[1], hit[0]
                _see(getattr(self, "near_o_%d" % i), hit[2] is not None)

    # ---- what the person does ----
    def _settle(self):
        """a letter typed just now counts before anything else happens. True when there was one."""
        self.timer.Stop()
        r = self.desk.open
        if r is None or r.gone:
            return False
        before = r.text
        self.desk.write(self.note_tb.Text)
        if self._recoded:
            self._recoded = False
            self.code_s.Text, offer = self.desk.recode(self.code_tb.Text)
            self._offer(offer)
            return True
        return r.text != before

    def _do(self, action, *values):
        self._settle()
        action(*values)
        self.relist()
        self.edit()

    def _typed(self, sender=None, args=None):
        try:                                                         # an error in a timer would reach Revit itself
            if self._recoded:
                self._settle()
                self.relist()
            else:
                self._settle()
                self.repaint()
            self.assist(bool(self.note_tb.IsKeyboardFocused))
        except Exception as ex:
            self.foot_tb.Text = u"%s" % ex

    def _note(self, sender, args):
        if not self._busy:
            self.timer.Stop()
            self.timer.Start()

    def _code(self, sender, args):
        if not self._busy:
            self._recoded = True
            self.timer.Stop()
            self.timer.Start()

    def _offer(self, code):
        """a code to take with one click. Never put in the box by itself."""
        self.offer = code
        _see(self.code_u, code is not None)
        self.code_u.Content = u"Use %s" % code

    def _use_code(self, sender, args):
        if self.offer:
            self.code_tb.Text, self._recoded = self.offer, True
            self._code_done()

    def _note_done(self, sender, args):
        if self.desk.open is not None and not self._busy:
            self.assist()

    def _code_done(self, sender=None, args=None):
        """the box shows the code the note really got, once the person moves on."""
        if self._recoded:
            self._settle()
            self.relist()
        r = self.desk.open
        if r is not None and self.code_tb.Text != r.code:
            busy, self._busy = self._busy, True
            self.code_tb.Text = r.code
            self._busy = busy

    def _section(self, i):
        def click(sender, args):
            if self.desk.open is None or i >= len(self.sections):
                return
            section = self.sections[i]
            groups = self.desk.groups_in(section)
            if len(groups) == 1:
                self._do(self.desk.move, groups[0].code)
            elif section is not self.desk.section_of(self.desk.open):
                self._settle()
                self._titles(section)
                self.group_cb.IsDropDownOpen = True                  # the next step
            else:
                self.edit()
        return click

    def _no_title(self, sender, args):
        """closed without choosing a title: the note is still where it was, so show that."""
        if not self._busy and self.group_cb.SelectedIndex < 0 and self.desk.open is not None:
            self._settle()
            self.edit()

    def _search(self, sender, args):
        _see(self.hint_tb, not self.search_tb.Text)
        if not self._busy:
            self._settle()
            self.desk.search = self.search_tb.Text
            self.relist()

    def _side(self, sender, args):
        item = self.side_lb.SelectedItem
        if not self._busy and item is not None:
            self._settle()
            self.desk.group = item.key
            if self.desk.show in (N.PAGE, N.LOST, N.FINISH):
                self.desk.show = N.ALL
            self.relist()

    def _select(self, sender, args):
        item = self.list_lb.SelectedItem
        if self._busy or item is None or item.Kind == u"head":
            return
        if item.Kind in (u"page", u"finish") and not self._titled():
            self.relist()                                            # the line isn't left chosen, so it can be clicked again
            return
        if item.Kind == u"page":
            self._do(self._from_page, item.key)
            return
        if item.Kind == u"finish":
            self._do(self._from_library, item.key)
            return
        if item.Kind == u"lost":
            self._settle()
            self.desk.pick(None)
            self.desk.lost = item.key
            self._counts()
            self.edit()
            return
        typed, count = self._settle(), len(self.desk.rows)
        if item.key not in self.desk.rows:                           # the open note itself, which got another code just now
            self.relist()
            self.edit()
            return
        self.desk.pick(item.key)
        if len(self.desk.rows) != count:
            self.relist()
        elif typed:
            self.repaint()
        self.edit()

    def _from_page(self, i):
        self.desk.add_page(i)
        self._fresh()

    def _titled(self):
        """a note needs a title to go under. Says so when this list has none."""
        if self.desk.groups():
            return True
        D.notice(u"This list needs a title first", u"Every note goes under a title, and this list has none. Add one in the %s, then "
                 u"open Keynotes again." % self.target, ok=u"Back to the notes", eyebrow=u"Keynotes")
        return False

    def _from_library(self, finish):
        self.desk.add_finish(finish)
        self._fresh()

    def _all_finishes(self):
        self.desk.add_finishes()
        self.desk.clear()
        self.desk.show = N.CHANGED
        self._fill_filters()

    def _write_lost(self, sender, args):
        if not self._titled():
            return
        back = self.desk.was_removed(self.desk.lost)
        self._do(self._write, self.desk.lost)
        if not back:
            self.note_tb.Focus()

    def _write(self, code):
        self.desk.write_missing(code)
        self._fresh()

    def _see_tags(self, sender, args):
        if self._may_leave():
            self.done(SELECT)

    def _library(self, sender, args):
        """another finishes library for this project, chosen in the button's own question."""
        self._settle()
        found = self.library()
        if found is not None:
            self.desk.use_library(*found)
            if self.desk.show == N.FINISH or self.desk.to_add():
                self.desk.clear()
                self._fill_filters()
                self.desk.show = N.FINISH if self.desk.to_add() else N.ALL
            self.relist()
            self.edit()

    def _fresh(self):
        """shows a note that was just made, whatever the filters were."""
        group, r = self.desk.group, self.desk.open
        self.desk.clear()
        if r is not None and group and r.under in self.desk.family(group):
            self.desk.group = group
        self._fill_filters()

    def _new(self, sender=None, args=None):
        if not self._titled():
            return
        self._settle()
        self.desk.new()
        self._fresh()
        self.relist()
        self.edit()
        self.note_tb.Focus()

    def _filter(self, box, name):
        def changed(sender, args):
            if not self._busy and box.SelectedItem is not None:
                self._settle()
                setattr(self.desk, name, u"%s" % box.SelectedItem)
                self.relist()
        return changed

    def _show(self, what):
        def click(sender, args):
            self._settle()
            self.desk.show = what
            self.relist()
        return click

    def _fill_filters(self):
        busy, self._busy = self._busy, True
        self.view_cb.SelectedItem, self.sheet_cb.SelectedItem = self.desk.view, self.desk.sheet
        self.search_tb.Text = self.desk.search
        self._busy = busy

    def _clear(self, sender, args):
        self._settle()
        self.desk.clear()
        self._fill_filters()
        self.relist()

    def _move(self, sender, args):
        i = self.group_cb.SelectedIndex
        if not self._busy and i >= 0:
            self._do(self.desk.move, self.groups[i].code)

    def _fix(self, i):
        def click(sender, args):
            self._settle()
            now = self.desk.faults.get(self.desk.open, [])           # worked out again, if a letter was typed just now
            fault = ([f for f in now if i < len(self.said) and f.text == self.said[i].text] or [None])[0]
            if fault is not None and fault.fix is not None:
                self._do(self.desk.fix, fault)
        return click

    def _know(self, i):
        def click(sender, args):
            if i < len(self.said) and self.said[i].word:
                try:
                    self._do(self.desk.know, self.said[i].word)
                except (IOError, OSError) as ex:
                    self.foot_tb.Text = u"The word counts for now, but it couldn't be kept: %s" % ex
        return click

    def _near(self, i, use):
        def click(sender, args):
            if i >= len(self.near):
                return
            _, text, row = self.near[i]
            if use:
                self._do(self.desk.use, text)
            elif row is not None:
                self._settle()
                self.desk.pick(row)
                if row not in [r for _, rows in self.desk.shown()[0] for r in rows]:
                    self.desk.clear()
                    self._fill_filters()
                self.relist()
                self.edit()
        return click

    def _how(self, sender, args):
        D.notice(u"How this project writes its notes", u"Read from the notes in this project. New codes follow it.",
                 detail=u"\n\n".join(u"%s\n%s" % (a.upper(), b) for a, b in self.habits) or u"There are no notes yet.",
                 ok=u"Back to the notes", eyebrow=u"Keynotes")

    # ---- review and save ----
    def _review(self, on):
        desk = self.desk
        if on:
            self._settle()
            desk.pick(None)
        self.reviewing = on
        _see(self.desk_g, not on)
        _see(self.review_g, on)
        _see(self.how_b, not on)
        _see(self.file_b, not on)
        _see(self.lib_b, not on)
        self.back_b.Content = u"Back" if on else u"Close"
        self.save_b.Content = u"Save" if on else u"Review and save"
        if on:
            words = {K.ADDED: u"New", K.CHANGED: u"Changed", K.REMOVED: u"Removed"}
            mine, more = desk.changes(), self.extra(desk)
            lines, names = [], dict((t.code, u"%s  %s" % (t.code, t.text)) for _, t in desk.titles())
            for state, some in ((u"", mine), (u"In the Excel already. ", more)):
                for c in some:
                    was, now = c.was or (u"", u""), c.now or (u"", u"")
                    moved = u"\nMoves to %s" if c.kind == K.CHANGED and was[1] != now[1] else u"\nUnder %s" if c.kind == K.ADDED else u""
                    lines.append(N.Line(u"diff", c.code, now[0] + (moved % names.get(now[1], now[1]) if moved else u""),
                                        state + (words[c.kind] if not state else u"%s in the text file" % words[c.kind]),
                                        was[0] if was[0] != now[0] else u""))
            self.diff_lb.ItemsSource = lines
            _see(self.text_ck, not self.must)
            self.review_tb.Text = u"Only these notes are written to the %s. Everything else in it stays as it is. A backup is made first." % self.target
            stopped = desk.stopped()
            self.stop_tb.Text = u"Go back and fix these first: %s." % u", ".join(stopped) if stopped else u""
            self.text_ck.Content = (u"Also write the text file and reload the keynotes in this model" if self.target == u"Excel"
                                    else u"Reload the keynotes in this model")
        else:
            self.relist()
            self.edit()
        self._counts()

    def _back(self, sender, args):
        if self.reviewing:
            self._review(False)
        else:
            self._cancel()

    def _save(self, sender, args):
        if not self.reviewing:
            self._review(True)
        elif not self.desk.stopped():
            self.publish = bool(self.text_ck.IsChecked)
            self.done(SAVE)

    def _cancel(self, sender=None, args=None):
        """Esc and the cross: one step back first, and never away from changes without asking."""
        if self.reviewing and sender is not self.close_b:
            self._review(False)
            return
        if self._may_leave():
            D.PocheWindow._cancel(self)

    def _files(self, sender, args):
        if self._may_leave():
            self.done(FILES)

    def _may_leave(self):
        self._settle()
        n = len(self.desk.changes())
        return not n or D.confirm(u"Leave without saving?", u"%d change%s would be lost." % (n, u"" if n == 1 else u"s"),
                                  yes=u"Leave", no=u"Stay", danger=True, eyebrow=u"Keynotes")


def show(desk, about, target=u"Excel", habits=(), extra=lambda desk: [], review=False, library=lambda: None, must=False):
    """(SAVE, also write and reload), (FILES, False) for another file, (SELECT, False), or (None, False). target: what the notes are written to, "Excel" or "text file".
    extra(desk): [Change] the text file needs besides, because the Excel is newer. review: open on what will change.
    library(): asks which finishes library this project uses. (name, finishes), or None to leave it as it is.
    must: the text file and the reload are part of the save, so there is no box for them."""
    w = _Keynotes(desk, about, target, habits, extra, review, library, must)
    try:
        w.ShowDialog()
    finally:
        w.timer.Stop()
    return w.result, w.result == SAVE and w.publish
