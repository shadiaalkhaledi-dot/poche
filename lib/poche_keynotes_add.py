# -*- coding: utf-8 -*-
"""Notes another Poché tool needs in the project's keynote file, before it places them.

    add(doc, home, [{"text", "group", "prefix"}]) -> {text: code}, or None

home is the folder exchange\\keynotes. The Keynotes window opens on what will change, with the missing notes in it, and saves them the
way it always does: backup, check, Excel, text file, reload. Call it without an open transaction or window.
"group" is a division (05) or a sheet series (200), "prefix" a code someone typed. Both may be empty.

A note the project has gives its own code. A note the person took out isn't in the answer. None: nothing can be placed,
and a window has said why, or the person closed it.
"""
import poche_keynotes as K
import poche_keynotes_run as run


def add(doc, home, notes):
    some = [{u"text": n[u"text"], u"group": u"%s" % (n.get(u"group") or u""), u"prefix": K.clean(n.get(u"prefix"))}
            for n in notes if K.plain(n.get(u"text"))]
    return run.Keynotes(doc, home).add(some) if some else {}
