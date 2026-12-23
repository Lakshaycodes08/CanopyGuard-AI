# Protocol v9, amendment 3 (2026-12-23, after a stopped first build, before any height or change is read)

What happened: the first build stopped before writing any tile. The 2010 survey stores point times as seconds of the week, with no date, so the median point time the protocol uses for the interval does not exist for it. (The two batches had admitted 31 and 40 of 60 tiles; nothing about heights or change was printed or saved.)

Change: the first survey's date is the midpoint of the flight period in its USGS metadata, 28 January to 19 March 2010, that is 22 February 2010. The largest possible error is 25 days, under 1% of an interval of about ten years. The second survey keeps its median point time, which falls in early 2020 although its name says 2018. Landsat covers 1998 to 2009 and Hansen loss 2011 to 2020, as the protocol's rules give for these years.

Checked at the same time: at eight random points, ground elevation in the two surveys agrees to about 0.1 m, so both store heights in metres. The source files of the first survey are in feet.

Stated with the result: the interval, about ten years, is longer than in the training regions (8.0 to 9.0 years). Predictions are annual rates times the interval, as before.
