# Final presentation script: 8 minutes, 3 speakers

Team PhoneOCR: Yunxuan Li (YL), Xiaoci Cao (XC), David Chhuon-Chan (DC)

The script is about 1,000 words. At a calm 125 to 130 words per minute that is 7:45 to 8:00,
including the hand-overs. Each speaker passes to the next by name, so the hand-overs take no extra
time.

| # | Slide | Speaker | Time | Ends at |
|---|---|---|---|---|
| 1 | Title | YL | 0:20 | 0:20 |
| 2 | Objective, artifacts, metrics | YL | 0:50 | 1:10 |
| 3 | Dataset | XC | 0:50 | 2:00 |
| 4 | Methods per artifact | XC | 0:45 | 2:45 |
| 5 | Perspective results | DC | 0:55 | 3:40 |
| 6 | Shadow results | XC | 1:00 | 4:40 |
| 7 | Motion blur results | YL | 0:55 | 5:35 |
| 8 | All three combined | DC | 1:30 | 7:05 |
| 9 | Conclusion | YL | 0:50 | 7:55 |

Talk time per speaker: YL 2:55, XC 2:35, DC 2:25.

---

## 1. Title (YL, 0:20)

Hi everyone, we are Team PhoneOCR: I'm Yunxuan Li, with Xiaoci Cao and David Chhuon-Chan. Our
project is OCR preprocessing for phone-captured documents. We ask how much motion blur, shadows and
perspective hurt text recognition, and how much classical image processing can win back.

## 2. Objective, artifacts and metrics (YL, 0:50)

People photograph receipts, book pages and forms with a phone and expect searchable text. Each
artifact has a physical model. Blur is a convolution with a point-spread function. A shadow
multiplies the page by an illumination field. A tilted page is a homography.

This block diagram is our system. A photo goes through deblur, rectify and deshadow, then into
Tesseract with one fixed configuration. Our metric is the character error rate against the PDF's
text. Because the recognizer never changes, every difference comes from the preprocessing.

Every parameter was tuned on six pages and frozen before we scored the other twelve, and our
confidence intervals resample whole pages. Xiaoci will introduce the data.

## 3. Dataset (XC, 0:50)

We printed 18 pages from one PDF: six paper pages, five book pages, four tables and three receipts.
Each page was photographed 12 times with an iPhone under a desk lamp: one clean shot, three blurred,
three shadowed, three tilted at 15, 30 and 45 degrees, and two combo shots with all three defects at
once. That is 216 photos.

The chart shows the baseline. On text pages the CER goes from about 1% when clean to 42% blurred,
23% shadowed, 20% tilted and 60% with everything combined. Tables are already at 49% when clean,
because Tesseract reads table columns one after another, so we report them separately. We also
rendered the same pages synthetically with known parameters, to check our estimators.

## 4. Methods per artifact (XC, 0:45)

For every artifact we used the same recipe: write the model, implement a primary classical method,
compare it with a second classical method, and add one improvement aimed at our own photos.

- Perspective: page contour plus homography, against Hough lines with RANSAC.
- Shadow: estimate the background by morphological closing, divide, then binarize with Sauvola,
  against homomorphic filtering and Retinex.
- Blur: estimate the PSF from the cepstrum, then Wiener against Richardson-Lucy.

David will start with perspective.

## 5. Perspective (DC, 0:55)

Rectification is the most reliable fix. On the test text pages every method brings the CER from 22.5%
down to about 5%, and every page improves. The two detectors fail in different ways, as the pictures
show. A hard shadow splits the page, so Hough keeps only the lit half. A cloth fold gives Hough a long
straight line, and it overshoots.

Our improvement pools both detectors' candidates and keeps the largest one whose four sides really
are paper borders. That gives 5.2%. My contour implementation and Yunxuan's give the same result
under the shared protocol, which is a good sanity check.

For the whole system, rectifying also helps tables, because tilted rows are what make Tesseract read
a table column by column. Xiaoci, shadows.

## 6. Shadow (XC, 1:00)

Any smooth illumination estimate followed by division brings text pages from 24.7% to between 1% and
2%, because a shadow only scales the page and the strokes survive. The difference shows on tables.
The plain division still leaves four of nine table photos read in the wrong order, at 60 to 80% CER.

Our improved version, A+, finds the page first and fills everything outside it with paper tone
before dividing, so the dark desk never enters the illumination estimate. With that, every table
photo drops below 6%, an average of 2%, and text pages reach 0.9%. The lesson is that how you treat
the area outside the page matters more than which filter you use.

One honest caveat: receipts get slightly worse with every binarizing method, because their thin
strokes break. Yunxuan, blur.

## 7. Motion blur (YL, 0:55)

Blur is the hardest defect. We estimate the blur length and angle from the cepstrum and deconvolve
with Wiener or Richardson-Lucy. Both bring text pages from 43% to about 34%.

Our improvement sets the Wiener regularizer from the measured noise level of each photo instead of
one global constant. That gives 32.7%, and it is the only blur method whose confidence interval
excludes zero.

Book pages respond very well, as in this crop, which goes from 43% to 1%. Paper pages do not, because
real hand shake is a double image, not a straight line. On synthetic linear blur the same estimator
is almost perfect. So the limit is the model, not the estimator. David, all three together.

## 8. All three combined (DC, 1:30)

When a photo has all three defects, the question is which order to use. There are six orders. The
order that follows the imaging model, which is deblur, then rectify, then deshadow, is clearly best:
60.3% down to 14.0% on text pages, and all eleven pages improve. With Xiaoci's A+ as the shadow step
it is 13.1%, the same order and the same ranking.

The bad orders follow two rules. First, binarize last. If you deshadow, and therefore binarize, before
deblurring, the PSF estimate breaks and every stroke is doubled. Those orders are no better than
doing nothing. A control with a gray deshadow output fixes it, which confirms the cause. Second,
deshadow after rectifying. Whitening the background erases the page border, and the page was found
on only 11 of 36 photos instead of 35.

One more lesson: the chain made of the best single-defect methods scored 26%, not 14%. A chain has
to be chosen as a chain. Yunxuan will conclude.

## 9. Conclusion (YL, 0:50)

To sum up:

- Rectification is reliable, 22.5% to 5.2%.
- For shadows, keep the background out of the estimate: 0.9%, and tables from 40% to 2%.
- Blur is the limit, because real camera shake is not linear.
- With all three defects, order matters more than the method: deblur, rectify, deshadow, and
  binarize last.

Our limits are 18 pages, one phone and one recognizer. Next steps are non-linear blur kernels,
passing the page outline between steps, and comparing against learned models. The code, the data
and the report are on our GitHub. Thank you, and we are happy to take questions.

---

## Likely questions (any speaker)

- **Why not deep learning?** The course scope asked for classical, analyzable methods, and we have
  no training set. We review DeblurGAN, BEDSR-Net and DocUNet in the report as future references.
- **Why CER and not PSNR?** OCR is the goal, and a sharper-looking image can read worse. PSNR is
  only meaningful on the synthetic set, where a pixel-aligned original exists.
- **Are the differences significant?** Only 7 test text pages, so small gaps are not resolved. The
  big effects are: every method against no processing, P1 against the binarize-first orders, and
  A+ on tables.
