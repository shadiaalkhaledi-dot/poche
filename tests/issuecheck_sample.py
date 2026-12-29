# -*- coding: utf-8 -*-
"""An invented issue with one of everything Issue Check looks for. Used by the test and by the picture of the screen."""
R = [dict(seq=1, number=u"1", date=u"", description=u"50% Review", issued=True, visibility=u"CloudAndTagVisible"),
     dict(seq=2, number=u"2", date=u"", description=u"Client Comments", issued=False, visibility=u"CloudAndTagVisible"),
     dict(seq=3, number=u"3", date=u"", description=u"90% Review", issued=False, visibility=u"CloudAndTagVisible"),
     dict(seq=4, number=u"4", date=u"", description=u"Addendum 1", issued=False, visibility=u"CloudAndTagVisible")]


def sheet(number, name, *seqs, **kw):
    revs = [dict(r) for r in R if r["seq"] in seqs]
    return dict(model=kw.get("model", u"host"), uid=u"u-" + kw.get("model", u"host") + number, eid=u"9%d" % abs(hash(number)),
                number=number, name=name, placeholder=False, in_list=True, collection=None, titleblocks=1, views=1,
                schedules=0, revisions=[r["description"] for r in revs], revision_list=revs,
                current=revs[-1] if revs else {})


def u(number):
    return u"u-host" + number


SHEETS = [sheet(u"A0.0.01", u"Cover Sheet", 1, 3), sheet(u"A1.1.01", u"Level 1 Floor Plan", 1, 3),
          sheet(u"A1.1.02", u"Level 2 Floor Plan", 1, 3), sheet(u"A1.1.03", u"Roof Plan", 1, 3),
          sheet(u"A2.1.01", u"North and South Elevations", 1), sheet(u"A2.1.02", u"East and West Elevations", 1, 3),
          sheet(u"A3.1.01", u"Building Sections", 1, 3), sheet(u"A4.1.01", u"Wall Sections", 1, 3),
          sheet(u"A5.1.01", u"Plan Details", 1, 3, 4), sheet(u"A5.1.02", u"Stair Details", 3),
          sheet(u"A6.1.01", u"Door Schedule", 3), sheet(u"A6.1.02", u"Room Finishes"),
          sheet(u"A9.9.99", u"Not in this issue", 1), sheet(u"ZZZ", u"Working sheet"), sheet(u"Z.WP", u"Working sheet")]
LINK = [sheet(u"A3.1.01", u"Canopy Sections", 1, model=u"link"), sheet(u"A9.9.99", u"Canopy Notes", 1, model=u"link")]
SET = u"90% REVIEW - ZONE 9C"
RUN = dict(models=[dict(key=u"host", name=u"Main Building", path=u"host", is_host=True, loaded=True, print_sets={
               SET: [u(n) for n in (u"A0.0.01", u"A1.1.01", u"A1.1.02", u"A1.1.03", u"A2.1.01", u"A2.1.02", u"A3.1.01",
                                    u"A4.1.01", u"A5.1.01", u"A6.1.02")],
               u"50% REVIEW - ZONE 9C": [u(n) for n in (u"A9.9.99", u"A2.1.01", u"A1.1.01")], u"EMPTY": []}),
                   dict(key=u"link", name=u"Canopy", path=u"link", is_host=False, loaded=True, print_sets={}),
                   dict(key=u"civil", name=u"Site", path=u"civil", is_host=False, loaded=False)],
           sheets=SHEETS + LINK)


def cloud(i, seq, view, sheets, tagged=True):
    return dict(id=u"%d" % i, seq=seq, view=view, view_id=u"v" + view, sheets=[u(n) for n in sheets], tagged=tagged)


def view(i, name, title, number, shown=True):
    return dict(id=u"%d" % i, name=name, title=title, sheet=u(number), shown=shown)


EXTRA = dict(revisions=R, clouds=[
    cloud(1, 3, u"LEVEL 1 FLOOR PLAN", [u"A1.1.01"]), cloud(2, 1, u"LEVEL 1 FLOOR PLAN", [u"A1.1.01"]),
    cloud(3, 2, u"LEVEL 2 FLOOR PLAN", [u"A1.1.02"]), cloud(4, 2, u"LEVEL 2 FLOOR PLAN", [u"A1.1.02"]),
    cloud(5, 3, u"EAST ELEVATION", [u"A2.1.02"], False), cloud(6, 3, u"PARTIAL PLAN - LOBBY", []),
    cloud(7, 2, u"OLD PLAN", [u"A9.9.99"])],
    views=[view(11, u"LEVEL 1 FLOOR PLAN", u"", u"A1.1.01"), view(12, u"Section 12", u"", u"A4.1.01"),
           view(13, u"CD_PK3_STAIR 2", u"", u"A5.1.02"), view(14, u"Section 9", u"SECTION AT LOBBY", u"A3.1.01"),
           view(15, u"KEY PLAN Copy 1", u"", u"A1.1.01", False), view(16, u"Section 3", u"", u"A9.9.99")])
