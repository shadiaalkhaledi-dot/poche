# -*- coding: utf-8 -*-
"""The Door Check window: what needs a look on the left, the doors in the middle, the open door on the right.

It only shows a Desk (lib/poche_doors.py). It never touches the model: it closes with SHOW or SCHEDULE, and the button
does the rest. The list to Excel is saved with the window open, by the function it is given.

    show(desk, about, save, ...) -> SHOW | SCHEDULE | None
"""
import poche_dialogs as D

SHOW, SCHEDULE = u"show", u"schedule"
EYE, SEC = u"Doors", "views"

LOOK = u"""
<Style x:Key="Small" TargetType="TextBlock"><Setter Property="Foreground" Value="#5D6168"/><Setter Property="FontSize" Value="12"/>
  <Setter Property="TextWrapping" Value="Wrap"/></Style>
<Style x:Key="Head" TargetType="TextBlock"><Setter Property="FontFamily" Value="Jost, Segoe UI"/><Setter Property="FontSize" Value="15"/>
  <Setter Property="FontWeight" Value="Medium"/><Setter Property="Margin" Value="0,0,0,6"/></Style>
<Style x:Key="Dot" TargetType="Ellipse"><Setter Property="Width" Value="7"/><Setter Property="Height" Value="7"/>
  <Setter Property="Fill" Value="#E0960F"/><Setter Property="Margin" Value="0,5,8,0"/><Setter Property="VerticalAlignment" Value="Top"/></Style>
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
      <Trigger Property="IsMouseOver" Value="True"><Setter TargetName="bd" Property="Background" Value="#F1EFEA"/></Trigger>
      <Trigger Property="IsSelected" Value="True"><Setter TargetName="bd" Property="Background" Value="#ECEEF3"/>
        <Setter TargetName="bar" Property="Fill" Value="@ACCENT@"/></Trigger>
    </ControlTemplate.Triggers></ControlTemplate></Setter.Value></Setter>
  <Style.Triggers><DataTrigger Binding="{Binding Kind}" Value="head"><Setter Property="IsHitTestVisible" Value="False"/>
    <Setter Property="Focusable" Value="False"/></DataTrigger></Style.Triggers>
</Style></ListBox.ItemContainerStyle>"""

KIND = u"""<DataTemplate><Grid><Grid.ColumnDefinitions><ColumnDefinition Width="*"/><ColumnDefinition Width="Auto"/></Grid.ColumnDefinitions>
  <TextBlock Text="{Binding Text}" TextWrapping="Wrap"/>
  <TextBlock Grid.Column="1" Text="{Binding State}" Foreground="#5D6168" Margin="8,0,0,0" Typography.NumeralAlignment="Tabular"/></Grid></DataTemplate>"""

TICK = u"""<DataTemplate><Grid><Grid.ColumnDefinitions><ColumnDefinition Width="Auto"/><ColumnDefinition Width="*"/><ColumnDefinition Width="Auto"/></Grid.ColumnDefinitions>
  <Border x:Name="box" Width="15" Height="15" CornerRadius="3" BorderBrush="#BDB6AA" BorderThickness="1.2" Background="#FFFFFF" Margin="0,1,9,0" VerticalAlignment="Top">
    <Path x:Name="tk" Data="M2.5,6.5 L5.2,9.2 L10,3.4" Stroke="@ACCENT@" StrokeThickness="1.7" Visibility="Hidden"/></Border>
  <TextBlock x:Name="t" Grid.Column="1" Text="{Binding Text}" TextWrapping="Wrap" Foreground="#6B6F76"/>
  <TextBlock Grid.Column="2" Text="{Binding State}" Foreground="#5D6168" FontSize="12" Margin="8,1,0,0"/></Grid>
  <DataTemplate.Triggers><DataTrigger Binding="{Binding Mark}" Value="on"><Setter TargetName="box" Property="BorderBrush" Value="@ACCENT@"/>
    <Setter TargetName="tk" Property="Visibility" Value="Visible"/><Setter TargetName="t" Property="Foreground" Value="#1B2430"/></DataTrigger></DataTemplate.Triggers></DataTemplate>"""

DOOR = u"""<DataTemplate><Grid><Grid.ColumnDefinitions><ColumnDefinition Width="74"/><ColumnDefinition Width="*"/></Grid.ColumnDefinitions>
  <TextBlock x:Name="c" Text="{Binding Code}" FontWeight="Medium" TextTrimming="CharacterEllipsis" Typography.NumeralAlignment="Tabular"/>
  <StackPanel x:Name="p" Grid.Column="1" Margin="8,0,0,0"><TextBlock x:Name="t" Text="{Binding Text}" TextWrapping="Wrap"/>
    <Grid x:Name="s" Margin="0,1,0,0"><Grid.ColumnDefinitions><ColumnDefinition Width="Auto"/><ColumnDefinition Width="*"/></Grid.ColumnDefinitions>
      <Ellipse Style="{StaticResource Dot}"/><TextBlock Grid.Column="1" Text="{Binding State}" Style="{StaticResource Small}" LineHeight="18"/></Grid></StackPanel></Grid>
  <DataTemplate.Triggers><DataTrigger Binding="{Binding Kind}" Value="head"><Setter TargetName="c" Property="Visibility" Value="Collapsed"/>
    <Setter TargetName="s" Property="Visibility" Value="Collapsed"/><Setter TargetName="p" Property="Grid.Column" Value="0"/>
    <Setter TargetName="p" Property="Grid.ColumnSpan" Value="2"/><Setter TargetName="p" Property="Margin" Value="0,4,0,0"/>
    <Setter TargetName="t" Property="Foreground" Value="#6B6F76"/><Setter TargetName="t" Property="FontSize" Value="12"/>
    <Setter TargetName="t" Property="FontWeight" Value="Medium"/></DataTrigger></DataTemplate.Triggers></DataTemplate>"""

SAID = u"""<DataTemplate><Grid Margin="0,2"><Grid.ColumnDefinitions><ColumnDefinition Width="Auto"/><ColumnDefinition Width="*"/></Grid.ColumnDefinitions>
  <Ellipse Style="{StaticResource Dot}"/><TextBlock Grid.Column="1" Text="{Binding Text}" TextWrapping="Wrap"/></Grid></DataTemplate>"""

FIELD = u"""<DataTemplate><Border BorderBrush="#F0EBE3" BorderThickness="0,0,0,1" Padding="0,6"><Grid><Grid.ColumnDefinitions>
  <ColumnDefinition Width="124"/><ColumnDefinition Width="Auto"/><ColumnDefinition Width="*"/></Grid.ColumnDefinitions>
  <TextBlock Text="{Binding Code}" Foreground="#5D6168" TextWrapping="Wrap" Margin="0,0,8,0"/>
  <Ellipse x:Name="d" Grid.Column="1" Style="{StaticResource Dot}" Visibility="Collapsed"/>
  <TextBlock x:Name="t" Grid.Column="2" Text="{Binding Text}" TextWrapping="Wrap"/></Grid></Border>
  <DataTemplate.Triggers><DataTrigger Binding="{Binding Mark}" Value="check"><Setter TargetName="d" Property="Visibility" Value="Visible"/></DataTrigger>
    <DataTrigger Binding="{Binding Mark}" Value="none"><Setter TargetName="t" Property="Foreground" Value="#8A8E95"/></DataTrigger></DataTemplate.Triggers></DataTemplate>"""


def _list(name, template, pad):
    return (u'<ListBox x:Name="%s" BorderThickness="0" Background="Transparent" HorizontalContentAlignment="Stretch" '
            u'ScrollViewer.HorizontalScrollBarVisibility="Disabled" VirtualizingPanel.IsVirtualizing="True" '
            u'VirtualizingPanel.VirtualizationMode="Recycling" VirtualizingPanel.ScrollUnit="Pixel">%s'
            u'<ListBox.ItemTemplate>%s</ListBox.ItemTemplate></ListBox>'
            % (name, ITEM.replace(u"@PAD@", u"%d" % pad), template))


def _items(name, template):
    return u'<ItemsControl x:Name="%s" Focusable="False"><ItemsControl.ItemTemplate>%s</ItemsControl.ItemTemplate></ItemsControl>' % (name, template)


def body(height):
    return (
        u'<Grid Height="%d"><Grid.Resources>%s</Grid.Resources><Grid.ColumnDefinitions><ColumnDefinition Width="240"/>'
        u'<ColumnDefinition Width="*"/><ColumnDefinition Width="340"/></Grid.ColumnDefinitions>'
        # what to look for
        u'<Grid><Grid.RowDefinitions><RowDefinition Height="Auto"/><RowDefinition Height="Auto"/><RowDefinition Height="Auto"/><RowDefinition Height="*"/></Grid.RowDefinitions>'
        u'<TextBlock Text="What needs a look" Style="{StaticResource Head}"/><Border Grid.Row="1">%s</Border>'
        u'<StackPanel x:Name="columns_p" Grid.Row="2" Margin="0,16,0,4"><TextBlock Text="Schedule columns" Style="{StaticResource Head}" Margin="0,0,0,2"/>'
        u'<TextBlock Text="Tick the ones that must be filled in." Style="{StaticResource Small}"/></StackPanel><Border Grid.Row="3" Margin="-12,0,0,0">%s</Border></Grid>'
        # the doors
        u'<Grid Grid.Column="1" Margin="20,0"><Grid.RowDefinitions><RowDefinition Height="Auto"/><RowDefinition Height="*"/></Grid.RowDefinitions>'
        u'<Grid Margin="0,0,0,10"><TextBox x:Name="search_tb"/><TextBlock x:Name="hint_tb" Text="Search by mark, room or type" Foreground="#74787F" '
        u'Margin="13,0,0,0" VerticalAlignment="Center" IsHitTestVisible="False"/></Grid>'
        u'<Border Grid.Row="1" Background="#FFFDF9" BorderBrush="#E6E0D7" BorderThickness="1" CornerRadius="10" Padding="5"><Grid>%s'
        u'<TextBlock x:Name="none_tb" Style="{StaticResource Small}" Margin="12,10"/></Grid></Border></Grid>'
        # the open door
        u'<ScrollViewer Grid.Column="2" VerticalScrollBarVisibility="Auto" Focusable="False"><StackPanel Margin="0,0,8,0">'
        u'<TextBlock x:Name="pick_tb" Text="Choose a door to see what the schedule says about it." Style="{StaticResource Small}" Margin="0,8,0,0"/>'
        u'<StackPanel x:Name="door_p"><TextBlock x:Name="door_tb" Style="{StaticResource Head}" FontSize="19" TextWrapping="Wrap" Margin="0,0,0,2"/>'
        u'<TextBlock x:Name="place_tb" Style="{StaticResource Small}" Margin="0,0,0,10"/>'
        u'<Border Background="#FFFDF9" BorderBrush="#E6E0D7" BorderThickness="1" CornerRadius="10" Padding="13,9" Margin="0,0,0,8">%s</Border>%s</StackPanel>'
        u'<TextBlock x:Name="notes_tb" Style="{StaticResource Small}" Margin="0,14,0,0"/></StackPanel></ScrollViewer></Grid>'
        % (height, LOOK, _list(u"kinds_lb", KIND, 5), _list(u"ticks_lb", TICK, 4), _list(u"doors_lb", DOOR, 6), _items(u"said_ic", SAID),
           _items(u"fields_ic", FIELD)))


CODE = u"Poch\u00e9 shows what is empty or disagrees. It doesn't check the building code."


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


class _Doors(D.PocheWindow):
    def __init__(self, desk, about, save, more):
        self.desk, self.save, self._busy = desk, save, False
        width, height = _room()
        links = u'<Button x:Name="schedule_b" Content="Use another schedule" Style="{StaticResource Link}"/>'
        D.PocheWindow.__init__(self, u"Door check", body(height),
                               [(u"excel_b", u"Save the list to Excel", u"secondary"), (u"show_b", u"Show this door in Revit", u"primary")],
                               message=about, eyebrow=EYE, section=SEC, width=width, links=links,
                               foot=u"Nothing in the model changes.")
        _see(self.schedule_b, more)
        _see(self.columns_p, len(desk.columns) > 0)
        self.kinds_lb.SelectionChanged += self._kind
        self.ticks_lb.SelectionChanged += self._tick
        self.doors_lb.SelectionChanged += self._door
        self.doors_lb.MouseDoubleClick += self._twice
        self.search_tb.TextChanged += self._search
        self.schedule_b.Click += lambda s, a: self.done(SCHEDULE)
        self.show_b.Click += self._show
        self.excel_b.Click += self._excel
        self.sides()
        self.relist()

    # ---- show what the desk says ----
    def sides(self):
        """the kinds and the columns, which change together with a tick."""
        self._busy = True
        kinds = self.desk.kinds()
        self.kinds_lb.ItemsSource = kinds
        self.kinds_lb.SelectedItem = [k for k in kinds if k.key == self.desk.kind][0]
        self.ticks_lb.ItemsSource = self.desk.ticks()
        self.notes_tb.Text = u"\n\n".join(self.desk.notes + [CODE])
        self._busy = False

    def relist(self):
        self._busy, desk = True, self.desk
        lines = desk.lines()
        self.doors_lb.ItemsSource = lines
        here = [x for x in lines if x.Kind == u"door" and x.key == desk.open]
        if not here:
            desk.open = None
        else:
            self.doors_lb.SelectedItem = here[0]
            self.doors_lb.ScrollIntoView(here[0])
        _see(self.none_tb, not lines)
        self.none_tb.Text = (u"Nothing here. Try other words." if desk.search.strip() else
                             u"Every door has a mark of its own, and nothing is empty or disagrees." if desk.columns else
                             u"Every door has a mark of its own, and the ratings agree.")
        self.excel_b.IsEnabled = bool(lines)
        self._busy = False
        self.detail()

    def detail(self):
        desk = self.desk
        _see(self.pick_tb, desk.open is None and bool(desk.order))
        _see(self.door_p, desk.open is not None)
        self.show_b.IsEnabled = desk.open is not None
        if desk.open is not None:
            self.door_tb.Text, self.place_tb.Text = desk.title(), desk.place()
            self.said_ic.ItemsSource = desk.told_lines()
            self.fields_ic.ItemsSource = desk.fields()

    # ---- what the person does ----
    def _kind(self, sender, args):
        item = self.kinds_lb.SelectedItem
        if not self._busy and item is not None:
            self.desk.kind = item.key
            self.relist()

    def _tick(self, sender, args):
        item = self.ticks_lb.SelectedItem
        if not self._busy and item is not None:
            self.desk.tick(item.key)
            self.sides()                                             # a new list, so the same line can be clicked again
            self.relist()

    def _door(self, sender, args):
        item = self.doors_lb.SelectedItem
        if not self._busy and item is not None and item.Kind == u"door":
            self.desk.open = item.key
            self.detail()

    def _twice(self, sender, args):
        """a double click on the scroll bar isn't one on a door."""
        hit = getattr(args, "OriginalSource", None)
        line = getattr(hit, "DataContext", None)
        if self.desk.open is not None and getattr(line, "key", None) == self.desk.open:
            self._show()

    def _search(self, sender, args):
        _see(self.hint_tb, not self.search_tb.Text)
        if not self._busy:
            self.desk.search = self.search_tb.Text
            self.relist()

    def _show(self, sender=None, args=None):
        if self.desk.open is not None:
            self.done(SHOW)

    def _excel(self, sender, args):
        try:
            self.foot_tb.Text = self.save(self.desk.rows())
        except Exception as ex:
            self.foot_tb.Text = u"The list was not saved: %s" % ex


def show(desk, about, save, more=False):
    """more: there is another door schedule to choose. save(rows) writes the list and says where."""
    w = _Doors(desk, about, save, more)
    w.ShowDialog()
    return w.result
