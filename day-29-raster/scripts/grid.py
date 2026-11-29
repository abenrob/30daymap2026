"""The render grid shared by every step: Lambert-93 (EPSG:2154), 1.08 km per pixel.

1080 x 1350 pixels is the 4:5 LinkedIn video frame. The box puts mainland France
and Corsica between the title block at the top and the legend block at the bottom.
"""
WIDTH, HEIGHT = 1080, 1350          # pixels
PIXEL = 1080.0                      # metres per pixel
X0, Y1 = 88_000.0, 7_272_000.0      # top-left corner (Lambert-93 metres)
X1 = X0 + WIDTH * PIXEL             # 1 254 400
Y0 = Y1 - HEIGHT * PIXEL            # 5 814 000
