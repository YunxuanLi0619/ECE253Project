# Final presentation script: 7:44, 3 speakers

Speakers, in order: David Chhuon-Chan (DC), Xiaoci Cao (XC), Yunxuan Li (YL)

Each speaker presents one continuous block, so there are only two hand-overs:

1. **David (slides 1-3):** introduction, system and dataset
2. **Xiaoci (slides 4-6):** methods, perspective and shadow
3. **Yunxuan (slides 7-9):** blur, all three combined, and the conclusion

| # | Slide | Speaker | Time | Ends at |
|---|---|---|---|---|
| 1 | Title | DC | 0:22 | 0:22 |
| 2 | Objective, artifacts, metrics | DC | 0:54 | 1:16 |
| 3 | Dataset | DC | 0:58 | 2:14 |
| 4 | Methods per artifact | XC | 0:42 | 2:56 |
| 5 | Perspective results | XC | 1:00 | 3:56 |
| 6 | Shadow results | XC | 0:51 | 4:47 |
| 7 | Motion blur results | YL | 0:51 | 5:38 |
| 8 | All three combined | YL | 1:15 | 6:53 |
| 9 | Conclusion | YL | 0:51 | 7:44 |

Talk time per speaker: DC 2:14, XC 2:33, YL 2:57.

The script is 931 words. At 125 words per minute, plus about 2 seconds per slide change, it runs
7:44. Rehearse with a timer: 7:40 to 7:50 leaves a margin inside the 8:00 ± 15 s limit.

---

## 1. Title (DC, 0:22)

Hi everyone. I'm David Chhuon-Chan, and together with Xiaoci Cao and Yunxuan Li we worked on OCR
preprocessing for phone-captured documents. We ask how much motion blur, shadows and perspective
hurt text recognition, and how much classical image processing can win back.

## 2. Objective, artifacts and metrics (DC, 0:54)

People photograph receipts, book pages and forms with a phone and expect searchable text. Each
artifact has a physical model. Blur is a convolution with a point-spread function. A shadow
multiplies the page by an illumination field. A tilted page is a homography.

This block diagram is our system. A photo goes through deblur, rectify and deshadow, then into
Tesseract with one fixed configuration. Our metric is the character error rate against the PDF's
text. Because the recognizer never changes, every difference comes from the preprocessing.

Every parameter was tuned on six pages and frozen before we scored the other twelve, and our
confidence intervals resample whole pages.

## 3. Dataset (DC, 0:58)

I photographed the dataset. We printed 18 pages from one PDF: six paper pages, five book pages, four
tables and three receipts. Each page was shot 12 times with an iPhone under a desk lamp: one clean
shot, three blurred, three shadowed, three tilted at 15, 30 and 45 degrees, and two combo shots with
all three defects at once. That is 216 photos.

The chart shows the baseline. On text pages the CER goes from about 1% when clean to 42% blurred,
23% shadowed, 20% tilted and 60% with everything combined. Tables are already at 49% when clean,
because Tesseract reads table columns one after another, so we report them separately. Xiaoci will
present the methods.

## 4. Methods per artifact (XC, 0:42)

For every artifact we used the same recipe: write the model, implement a primary classical method,
compare it with a second one, and add one improvement aimed at our own photos. Each result slide
shows the methods, how they compare, and the effect on the whole system.

- Perspective: page contour plus homography, against Hough lines with RANSAC.
- Shadow: background estimate by morphological closing, division and Sauvola, against homomorphic
  filtering and Retinex.
- Blur: a cepstral PSF estimate, then Wiener against Richardson-Lucy.

## 5. Perspective (XC, 1:00)

Rectification is the most reliable fix. On the test text pages every method brings the CER from 22.5%
down to about 5%, and every page improves. The two detectors fail in different ways, as the pictures
show. A hard shadow edge is a long straight line, so Hough keeps only the lit half. A cloth fold gives
Hough another long line, and it overshoots.

The improved version pools both detectors' candidates and keeps the largest one whose four sides
really are paper borders. That gives 5.2%. David's contour implementation and Yunxuan's give the
same result, which is a good sanity check.

For the whole system, rectifying also helps tables, because tilted rows make Tesseract read a table
column by column.

## 6. Shadow (XC, 0:51)

Any smooth illumination estimate followed by division brings text pages from 24.7% to between 1% and
2%, because a shadow only scales the page. The difference shows on tables: plain division still
leaves four of nine table photos read in the wrong order.

My improved version, A+, finds the page first and fills everything outside it with paper tone before
dividing, so the dark desk never enters the estimate. Every table photo then drops below 6%, an
average of 2%, and text pages reach 0.9%.

One caveat: receipts get slightly worse with every binarizing method, because their thin strokes
break. Yunxuan, blur.

## 7. Motion blur (YL, 0:51)

Blur is the hardest defect. We estimate the blur length and angle from the cepstrum and deconvolve
with Wiener or Richardson-Lucy. Both bring text pages from 43% to about 34%. Our improvement sets the
Wiener regularizer from each photo's measured noise level. That gives 32.7%, the only blur method
whose interval excludes zero.

Book pages respond very well, like this crop, which goes from 43% to 1%. Paper pages do not, because
real hand shake is a double image, not a straight line. On synthetic linear blur the same estimator
is almost perfect, so the limit is the model, not the estimator.

## 8. All three combined (YL, 1:15)

When a photo has all three defects, the question is which of the six orders to use. The order that
follows the imaging model, deblur, then rectify, then deshadow, is clearly best: 60.3% down to 14.0%
on text pages, and all eleven pages improve. With Xiaoci's A+ as the shadow step it is 13.1%, with
the same ranking.

The bad orders follow two rules. First, binarize last. Deshadowing binarizes, and doing it before
deblurring breaks the PSF estimate and doubles every stroke. Those orders are no better than doing
nothing, and a control with a gray deshadow output fixes it, which confirms the cause. Second,
deshadow after rectifying. Whitening the background erases the page border, and the page was found
on only 11 of 36 photos instead of 35.

One more lesson: the chain made of the best single-defect methods scored 26%, not 14%. A chain has
to be chosen as a chain.

## 9. Conclusion (YL, 0:51)

To sum up:

- Rectification is reliable: 22.5% to 5.2%.
- For shadows, keep the background out of the estimate: 0.9%, and tables from 40% to 2%.
- Blur is the limit, because real camera shake is not linear.
- With all three defects, order matters more than the method: deblur, rectify, deshadow, and
  binarize last.

Our limits are 18 pages, one phone and one recognizer. Next steps are non-linear blur kernels,
passing the page outline between steps, and comparing against learned models. The code, the data
and the report are on our GitHub. Thank you, and we are happy to take questions.

---

## Likely questions (answered by the owner of the topic)

- **Why not deep learning?** (YL) The course scope asked for classical, analyzable methods, and we
  have no training set. We review DeblurGAN, BEDSR-Net and DocUNet in the report as future
  references.
- **Why CER and not PSNR?** (YL) OCR is the goal, and a sharper-looking image can read worse. PSNR is
  only meaningful on the synthetic set, where a pixel-aligned original exists.
- **Are the differences significant?** (YL) Only 7 test text pages, so small gaps are not resolved.
  The big effects are: every method against no processing, P1 against the binarize-first orders,
  and A+ on tables.
- **How was the data captured?** (DC) One iPhone, one desk lamp; blur from moving the phone during
  the exposure, shadows cast by a hand or an object, and tilts of 15, 30 and 45 degrees.
