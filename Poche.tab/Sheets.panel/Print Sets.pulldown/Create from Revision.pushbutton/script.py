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
__doc__ = (u"Makes a print set from every sheet that carries a revision, named by this project's naming system (or typed).\n\nUse when: issuing a revision.\nChanges in the model: adds or updates one print set.")

from poche_names import name_of
import collections

from pyrevit import revit, DB, script, forms
import poche_ui as ui
import poche_naming as N
import poche_printsets as P
import poche_dialogs as D
import poche_schedule as SCH
import poche_sheets as SH

doc = revit.doc
out = script.get_output()
accent = ui.setup(out, u"Poché · Create from Revision", "sheets")

system, system_source = SCH.current_system(doc)
stage_param = (system or {}).get(u"stage_parameter", u"Stage")

# ---- 1. pick a revision ------------------------------------------------------
revs = [doc.GetElement(i) for i in DB.Revision.GetAllRevisionIds(doc)]
revs = sorted([r for r in revs if r is not None], key=lambda r: -r.SequenceNumber)
if not revs:
    D.notice(u"No revisions yet", u"This model has no revisions to make a print set from.", ok=u"Close")
    script.exit()
by_id = dict((r.Id.ToString(), r) for r in revs)
picked = D.pick([(r.Id.ToString(), u"%d" % r.SequenceNumber, r.Description or u"(no description)",
                  r.RevisionDate or u"no date") for r in revs],
                u"Which revision?", message=u"Newest first. Type to search by number, date or description.",
                button=u"Use this revision", noun=u"revisions", lead_width=46, width=600)
if not picked:
    script.exit()
rev = by_id[picked]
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
    D.notice(u"No sheets carry this revision", rev.Description or u"", ok=u"Close")
    script.exit()

stages, cols = SH.counts(doc, sheets, stage_param)

prefix, item, notes = N.suggest_parts(system, rev.Description or u"", stages, cols)
existing = dict((name_of(s).strip().lower(), s) for s in DB.FilteredElementCollector(doc).OfClass(DB.ViewSheetSet))

# ---- 3. one window: Prefix / Name / Description + live preview ---------------------
CODES = [c.get(u"code") for c in (system or {}).get(u"codes", [])]
KINDS = [k.get(u"kind") for k in (system or {}).get(u"kinds", [])]
if system and system.get(u"default_kind") and system[u"default_kind"] not in KINDS:
    KINDS.append(system[u"default_kind"])
CHIP_XAML, CHIP_NAMES = D.chips_xaml([(u"Codes", CODES), (u"Kinds", KINDS)])
CAPS = u'Foreground="#8A8E95" FontFamily="Jost, Segoe UI" FontSize="10.5" Margin="0,0,0,6"'
BODY = u"""<StackPanel>
  <Grid>
    <Grid.ColumnDefinitions><ColumnDefinition Width="170"/><ColumnDefinition Width="150"/><ColumnDefinition Width="*"/></Grid.ColumnDefinitions>
    <Grid.RowDefinitions><RowDefinition/><RowDefinition/></Grid.RowDefinitions>
    <TextBlock Text="%s" %s/>
    <TextBlock Grid.Column="1" Text="%s" %s Margin="12,0,0,6"/>
    <TextBlock Grid.Column="2" Text="%s" %s Margin="12,0,0,6"/>
    <TextBox x:Name="prefix_tb" Grid.Row="1" FontSize="14"/>
    <TextBox x:Name="name_tb" Grid.Row="1" Grid.Column="1" Margin="12,0,0,0" FontSize="14"/>
    <TextBox x:Name="desc_tb" Grid.Row="1" Grid.Column="2" Margin="12,0,0,0" FontSize="14"/>
  </Grid>
  <TextBlock Text="%s" Foreground="#8A8E95" FontSize="12" Margin="0,10,0,0" TextWrapping="Wrap"/>
  %s
  <Border Background="#FFFDF9" BorderBrush="#E6E0D7" BorderThickness="1" CornerRadius="10" Padding="16,12" Margin="0,16,0,0">
    <StackPanel>
      <TextBlock Text="%s" Foreground="#8A8E95" FontFamily="Jost, Segoe UI" FontSize="10.5"/>
      <TextBlock x:Name="preview_tb" Foreground="#1B2430" FontFamily="Jost, Segoe UI" FontSize="19" FontWeight="Medium"
                 TextWrapping="Wrap" Margin="0,5,0,0"/>
      <TextBlock x:Name="warn_tb" Foreground="#B45309" TextWrapping="Wrap" Margin="0,4,0,0"/>
    </StackPanel>
  </Border>
  <TextBlock x:Name="sheets_tb" Foreground="#5D6168" FontSize="12" TextWrapping="Wrap" Margin="0,12,0,0"/>
</StackPanel>""" % (D.spaced(u"Prefix"), CAPS, D.spaced(u"Name"), CAPS.replace(u' Margin="0,0,0,6"', u""),
                    D.spaced(u"Description \u00b7 optional"), CAPS.replace(u' Margin="0,0,0,6"', u""),
                    D.esc(u"Click a code and a kind to build the prefix, or type anything." if CHIP_NAMES else
                          u"No naming system in this project yet (Print Sets > Naming System). Type the prefix."),
                    CHIP_XAML, D.spaced(u"Print set name"))


class CreateWindow(D.PocheWindow):
    def __init__(self):
        why = u"; ".join(notes)
        msg = u"Revision %d  \u00b7  %s  \u00b7  %s\nSuggested from the revision%s%s." % (
            rev.SequenceNumber, rev.RevisionDate or u"no date", rev.Description or u"",
            {u"schedule": u" and the project's naming schedule", u"model": u" and the project's naming system"}
            .get(system_source, u""), (u" (%s)" % why) if why else u"")
        D.PocheWindow.__init__(self, u"Create a print set from a revision", BODY,
                               [(u"cancel_b", u"Cancel", u"secondary"), (u"create_b", u"Create print set", u"primary")],
                               message=msg, width=640)
        self.prefix_tb.Text = prefix
        self.name_tb.Text = item
        self.desc_tb.Text = u""
        nums = u", ".join(s.SheetNumber for s in sheets[:14]) + (u" \u2026" if len(sheets) > 14 else u"")
        where = u""
        if cols:
            where = u"\nSheet collection%s: %s" % (u"" if len(cols) == 1 else u"s", u", ".join(
                u"%s (%d)" % kv for kv in cols.most_common(4)))
        self.sheets_tb.Text = u"%d sheet%s: %s%s" % (len(sheets), u"" if len(sheets) == 1 else u"s", nums, where)
        for tb in (self.prefix_tb, self.name_tb, self.desc_tb):
            tb.TextChanged += self.update_preview
        for n, t, gi in CHIP_NAMES:
            getattr(self, n).Click += self.chip_click
        self.create_b.Click += self.create_click
        self.cancel_b.Click += self._cancel
        self.update_preview(None, None)
        self.name_tb.Focus()
        self.name_tb.SelectAll()

    def chip_click(self, sender, args):
        """A code chip replaces the code word in the prefix, a kind chip the kind word; click again removes it."""
        t = u"%s" % sender.Content
        group = CODES if t in CODES else KINDS
        words = self.prefix_tb.Text.split()
        had = t in words
        words = [w for w in words if w.upper() not in [g.upper() for g in group]]
        if not had:
            if group is CODES:
                words.insert(0, t)
            else:
                at = 1 if words and words[0].upper() in [c.upper() for c in CODES] else 0
                words.insert(at, t)
        self.prefix_tb.Text = u" ".join(words)

    def accept(self):
        if self.create_b.IsEnabled:
            self.create_click(None, None)

    def final_name(self):
        return N.join_name(self.prefix_tb.Text, self.name_tb.Text, self.desc_tb.Text)

    def update_preview(self, sender, args):
        words = [w.upper() for w in self.prefix_tb.Text.split()]
        for n, t, gi in CHIP_NAMES:
            getattr(self, n).Tag = u"on" if t.upper() in words else None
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
        self.done(self.final_name())


win = CreateWindow()
win.ShowDialog()
name = win.result
if not name:
    script.exit()

# ---- 4. create (or update) the set --------------------------------------------------
pm = doc.PrintManager
target = existing.get(name.strip().lower())
t = DB.Transaction(doc, u"Poché: print set from revision")
t.Start()
try:
    orig_range = pm.PrintRange
    pm.PrintRange = DB.PrintRange.Select
    vss = pm.ViewSheetSetting      # only available once the range is Select (Revit throws otherwise)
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
    D.notice(u"Nothing was changed", u"Revit did not accept the print set.", detail=u"%s" % e, ok=u"Close")
    script.exit()

rows = u"".join(u'<div class="dt-sheet"><span class="dt-sn">%s</span>%s</div>'
                % (ui.esc(s.SheetNumber), ui.esc(name_of(s))) for s in sheets)
out.print_html(u'<div class="dt-page">%s%s<div class="dt-label">Sheets</div>'
               u'<div class="dt-card"><div class="dt-sheets" style="margin:0;border:none;background:none">%s</div></div>%s</div>'
               % (ui.header(u"Print Sets", u"%s: %s" % (did, name),
                            u"From revision %d · %s" % (rev.SequenceNumber, rev.Description or u"")),
                  ui.stats([(len(sheets), u"Sheets", None)]), rows,
                  ui.footer([u"Revision", u"ViewSheet.GetAllRevisionIds", u"ViewSheetSetting.SaveAs"])))
