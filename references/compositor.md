# Local compositor contract

Run from the skill directory with a Python environment containing Pillow (install within a virtual environment if needed):

    python -m pip install -r requirements.txt
    python scripts/compose.py "source.jpg" "design.json" "poster.png"

Use one local, still, opaque photo Pillow can decode. Request a full-size RGB JPEG or PNG for unsupported sources. The output is a new PNG; existing files are never overwritten. Use --font to specify a local serif font if none is found; see --help for options.

Write a JSON recipe like this. The example shows syntax only: choose marks, colors, and title from the user's photo.

    {
      "title": "Where Water Slips",
      "title_align": "left",
      "motif_box": [0.24, 0.27, 0.52, 0.27],
      "marks": [
        {"kind": "line", "points": [[0.02, 0.69], [0.66, 0.61]], "weight": 0.024, "color": "#667570"},
        {"kind": "line", "points": [[0.72, 0.6], [0.98, 0.57]], "weight": 0.024, "color": "#667570"},
        {"kind": "polygon", "points": [[0.7, 0.55], [0.84, 0.36], [0.93, 0.55]], "color": "#9D8E75"}
      ]
    }

- Required: title (2–5 words) and marks (1–24). Optional: subtitle (3–7 words) and title_align (center by default, or left).
- motif_box is an optional [x, y, width, height] in panel fractions from the top-left; default [0.29, 0.25, 0.42, 0.40]. Leave at least 5% on the sides and keep the box between 5% and 72% of panel height. The bottom is reserved for type.
- Marks are painted in order. Each takes kind and a photo-derived #RRGGBB color. A line or polygon uses normalized points inside the motif box; a line also needs weight as a fraction of its shorter side (0.001–0.1). An ellipse uses a normalized [x, y, width, height] box. Use polygons with a few intermediate points for tapered or organic silhouettes.
- Optional title_color is a dark photo-derived tone. Otherwise the darkest mark is used. The renderer darkens the title color only as needed for legibility against ivory.
- Optional photo_fraction (0.30–0.75) targets the photo's share of final height. The default follows the source orientation. A portrait canvas constraint can increase panel height for very wide photos. Adjust the panel height, not the crop.

The renderer applies EXIF orientation, honors a valid embedded color profile, only scales the full photo down when needed, and writes a lossless sRGB PNG without carrying over source EXIF metadata. Visual review still matters: schema checks can't tell if the abstraction or title fits the photograph.
