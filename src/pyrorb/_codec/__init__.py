"""Input format implementations behind :mod:`pyrorb.rorb_codec`.

Keep public dispatch in the facade. The format modules depend on source and
writer primitives, never on the facade. Saved settings and native reports
continue to use :mod:`pyrorb.rorb_readers` through the existing adapters.
"""
