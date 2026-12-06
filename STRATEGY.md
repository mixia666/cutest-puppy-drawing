# Strategy — Draw the Cutest Puppy

The judge compares two puppy pictures and picks the cuter at first glance.
So the whole picture is built around one thing: the cutest possible puppy
face, big and front-and-centre, readable in a single glance.

- **One huge face.** The head fills most of the frame, so the judge sees the
  puppy immediately at any thumbnail size. Huge dark round eyes with big
  white highlights, long floppy ears, a big black nose.
- **Happy and warm.** Open mouth with a pink tongue out, blush cheeks, a
  sunny blue sky with clouds, green grass with little flowers, a butterfly.
- **Originality.** The puppy is drawn entirely by this program
  (`main.py`, pure Python standard library, no image files read, no network):
  golden retriever, sitting, front paws with toe lines.
- **Gate-safe.** Output is exactly 1024x1024 PNG, ~54 KB, far under the
  1 MiB / 1024x1024 gate caps; the program prints a warning if it ever
  exceeds them.
