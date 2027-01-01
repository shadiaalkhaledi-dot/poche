# -*- coding: utf-8 -*-
"""Families > Material Look. The look and the keynote of a linked model's material, on one of your own.

The steps are in lib/poche_material_look_run.py. Revit API and the sources: lib/poche_material_look.py.
"""
__title__ = "Material\nLook"
__doc__ = (u"Copies the look of a material in a linked model to one of your own: the shading colour, the transparency, and the "
           u"surface and cut patterns with their colours. The keynote comes along. Your material keeps its name.\n\n"
           u"Use when: a linked model has a material that yours should look like.\n"
           u"Changes in the model: one material, and a pattern that isn't in your project yet. One undo step, after a preview. "
           u"The linked model and the keynote file never change.")

import poche_material_look_run as run

run.run(__file__)
