# -*- coding: utf-8 -*-
"""Print Sets > Create from Revision.

Pick a revision; Poché finds every sheet carrying it and suggests a name from
the revision's description and this project's naming system:
    Prefix (CODE KIND)  -  Name  [Description]
One window with the three fields and a live preview; everything is editable.

API used, checked against Revit API 25.5 (dll2llm, 8 Dec 2026) and Revit 2025 help:
  Revision.GetAllRevisionIds(doc), Revision.Description / RevisionDate / SequenceNumber  db-r.md
  ViewSheet.GetAllRevisionIds() ....................... db-u-v.md
  ViewSheetSetting.InSession / CurrentViewSheetSet / SaveAs / Save, PrintRange.Select
      ............................................... db-u-v.md, help: PrintManager example
"""
__title__ = "Create from\nRevision"
__doc__ = "Make a print set from a revision's sheets, named by this project's system."

import collections

from pyrevit import revit, DB, script, forms
import poche_ui as ui
import poche_naming as N
import poche_printsets as P
import poche_store as store

doc = revit.doc
out = script.get_output()
accent = ui.setup(out, u"Poché · Create from Revision", "sheets")

system = store.load_system(doc)
stage_param = (system or {}).get(u"stage_parameter", u"Stage")

# ---- 1. pick a revision ------------------------------------------------------
revs = [doc.GetElement(i) for i in DB.Revision.GetAllRevisionIds(doc)]
revs = sorted([r for r in revs if r is not None], key=lambda r: -r.SequenceNumber)
if not revs:
    forms.alert(u"This model has no revisions.", exitscript=True)
labels = []
by_label = {}
for r in revs:
    lab = u"%3d  ·  %s  ·  %s" % (r.SequenceNumber, r.RevisionDate or u"no date", r.Description or u"(no description)")
    labels.append(lab)
    by_label[lab] = r
picked = forms.SelectFromList.show(labels, multiselect=False, title=u"Which revision? (newest first)",
                                   button_name=u"Use this revision")
if not picked:
    script.exit()
rev = by_label[picked]
rid = rev.Id.ToString()

# ---- 2. its sheets --------------------------------------------------------------
sheets = []
for sh in DB.FilteredElementCollector(doc).OfClass(DB.ViewSheet):
    if sh.IsPlaceholder:
        continue
    if rid in [x.ToString() for x in sh.GetAllRevisionIds()]:
        sheets.append(sh)
sheets.sort(key=lambda s: s.SheetNumber)
if not sheets:
    forms.alert(u"No sheets carry this revision.", sub_msg=rev.Description or u"", exitscript=True)

stages = collections.Counter()
for sh in sheets:
    p = sh.LookupParameter(stage_param)
    v = p.AsString() if p is not None else None
    if v:
        stages[v] += 1

prefix, item, notes = N.suggest_parts(system, rev.Description or u"", stages)
existing = dict((s.Name.strip().lower(), s) for s in DB.FilteredElementCollector(doc).OfClass(DB.ViewSheetSet))

# ---- 3. one window: Prefix / Name / Description + live preview ---------------------
XAML = u"""<Window xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation"
        xmlns:x="http://schemas.microsoft.com/winfx/2006/xaml"
        Title="Poché · Create from Revision" Width="600" SizeToContent="Height"
        WindowStartupLocation="CenterScreen" ResizeMode="NoResize" Topmost="True"
        Background="#F7F6F3" FontFamily="Segoe UI" FontSize="13">
  <StackPanel Margin="28,24,28,24">
    <TextBlock Text="POCHÉ  ·  PRINT SETS" Foreground="#6B6F76" FontSize="11" Margin="0,0,0,6"/>
    <TextBlock Text="Create a print set from a revision" Foreground="#1B2430" FontSize="20" FontWeight="SemiBold"/>
    <TextBlock x:Name="info_tb" Foreground="#5D6168" TextWrapping="Wrap" Margin="0,6,0,18"/>
    <Grid>
      <Grid.ColumnDefinitions>
        <ColumnDefinition Width="150"/><ColumnDefinition Width="140"/><ColumnDefinition Width="*"/>
      </Grid.ColumnDefinitions>
      <Grid.RowDefinitions><RowDefinition/><RowDefinition/></Grid.RowDefinitions>
      <TextBlock Grid.Column="0" Text="Prefix" Foreground="#1B2430" Margin="0,0,0,4"/>
      <TextBlock Grid.Column="1" Text="Name" Foreground="#1B2430" Margin="10,0,0,4"/>
      <TextBlock Grid.Column="2" Text="Description (optional)" Foreground="#1B2430" Margin="10,0,0,4"/>
      <TextBox x:Name="prefix_tb" Grid.Row="1" Grid.Column="0" Padding="6,5" BorderBrush="#C9C4BB"/>
      <TextBox x:Name="name_tb" Grid.Row="1" Grid.Column="1" Margin="10,0,0,0" Padding="6,5" BorderBrush="#C9C4BB"/>
      <TextBox x:Name="desc_tb" Grid.Row="1" Grid.Column="2" Margin="10,0,0,0" Padding="6,5" BorderBrush="#C9C4BB"/>
    </Grid>
    <Border Background="#FFFDF9" BorderBrush="#E6E0D7" BorderThickness="1" CornerRadius="10" Padding="14,10" Margin="0,18,0,0">
      <StackPanel>
        <TextBlock Text="PRINT SET NAME" Foreground="#6B6F76" FontSize="10"/>
        <TextBlock x:Name="preview_tb" Foreground="#1B2430" FontSize="17" FontWeight="SemiBold" TextWrapping="Wrap" Margin="0,4,0,0"/>
        <TextBlock x:Name="warn_tb" Foreground="#B45309" TextWrapping="Wrap" Margin="0,4,0,0"/>
      </StackPanel>
    </Border>
    <TextBlock x:Name="sheets_tb" Foreground="#5D6168" FontSize="12" TextWrapping="Wrap" Margin="0,12,0,0"/>
    <StackPanel Orientation="Horizontal" HorizontalAlignment="Right" Margin="0,20,0,0">
      <Button x:Name="cancel_b" Content="Cancel" Width="100" Height="34" Margin="0,0,10,0"
              Background="#F7F6F3" Foreground="#1B2430" BorderBrush="#C9C4BB"/>
      <Button x:Name="create_b" Content="Create print set" Width="150" Height="34"
              Background="#1B2430" Foreground="White" BorderThickness="0" FontWeight="SemiBold"/>
    </StackPanel>
  </StackPanel>
</Window>"""


class CreateWindow(forms.WPFWindow):
    def __init__(self):
        forms.WPFWindow.__init__(self, XAML, literal_string=True)
        self.result = None
        self.prefix_tb.Text = prefix
        self.name_tb.Text = item
        self.desc_tb.Text = u""
        why = u"; ".join(notes)
        self.info_tb.Text = u"Revision %d · %s · %s\nSuggested from the revision%s (%s)." % (
            rev.SequenceNumber, rev.RevisionDate or u"no date", rev.Description or u"",
            u" and this project's naming system" if system else u" (no naming system yet: Print Sets > Naming System)",
            why)
        nums = u", ".join(s.SheetNumber for s in sheets[:14]) + (u" …" if len(sheets) > 14 else u"")
        self.sheets_tb.Text = u"%d sheet%s: %s" % (len(sheets), u"" if len(sheets) == 1 else u"s", nums)
        for tb in (self.prefix_tb, self.name_tb, self.desc_tb):
            tb.TextChanged += self.update_preview
        self.create_b.Click += self.create_click
        self.cancel_b.Click += self.cancel_click
        self.update_preview(None, None)
        self.name_tb.Focus()

    def final_name(self):
        return N.join_name(self.prefix_tb.Text, self.name_tb.Text, self.desc_tb.Text)

    def update_preview(self, sender, args):
        name = self.final_name()
        self.preview_tb.Text = name or u"(empty)"
        warn = u""
        if not name:
            warn = u"The name is empty."
        elif P.bad_chars(name):
            warn = u"Not allowed in names: %s" % P.bad_chars(name)
        elif name.strip().lower() in existing:
            warn = u"A print set with this name exists: it will be updated with these sheets."
        self.warn_tb.Text = warn
        self.create_b.IsEnabled = bool(name) and not P.bad_chars(name)
        self.create_b.Content = u"Update print set" if name.strip().lower() in existing else u"Create print set"

    def create_click(self, sender, args):
        self.result = self.final_name()
        self.Close()

    def cancel_click(self, sender, args):
        self.result = None
        self.Close()


win = CreateWindow()
win.ShowDialog()
name = win.result
if not name:
    script.exit()

# ---- 4. create (or update) the set --------------------------------------------------
pm = doc.PrintManager
vss = pm.ViewSheetSetting
target = existing.get(name.strip().lower())
t = DB.Transaction(doc, u"Poché: print set from revision")
t.Start()
try:
    orig_range = pm.PrintRange
    pm.PrintRange = DB.PrintRange.Select
    vs = DB.ViewSet()
    for sh in sheets:
        vs.Insert(sh)
    if target is not None:
        vss.CurrentViewSheetSet = target
        vss.CurrentViewSheetSet.Views = vs
        try:
            vss.Save()
        except Exception:
            pass   # Save throws when nothing changed
        did = u"Updated"
    else:
        vss.CurrentViewSheetSet = vss.InSession
        vss.CurrentViewSheetSet.Views = vs
        if not vss.SaveAs(name):
            raise Exception(u"Revit refused to save the set as '%s'" % name)
        did = u"Created"
    vss.CurrentViewSheetSet = vss.InSession
    pm.PrintRange = orig_range
    if t.Commit() != DB.TransactionStatus.Committed:
        raise Exception(u"Revit did not commit the change")
except Exception as e:
    if t.HasStarted() and not t.HasEnded():
        t.RollBack()
    forms.alert(u"Nothing was changed.", sub_msg=u"%s" % e, exitscript=True)

rows = u"".join(u'<div class="dt-sheet"><span class="dt-sn">%s</span>%s</div>'
                % (ui.esc(s.SheetNumber), ui.esc(s.Name)) for s in sheets)
out.print_html(u'<div class="dt-page">%s%s<div class="dt-label">Sheets</div>'
               u'<div class="dt-card"><div class="dt-sheets" style="margin:0;border:none;background:none">%s</div></div>%s</div>'
               % (ui.header(u"Print Sets", u"%s: %s" % (did, name),
                            u"From revision %d · %s" % (rev.SequenceNumber, rev.Description or u"")),
                  ui.stats([(len(sheets), u"Sheets", None)]), rows,
                  ui.footer([u"Revision", u"ViewSheet.GetAllRevisionIds", u"ViewSheetSetting.SaveAs"])))
