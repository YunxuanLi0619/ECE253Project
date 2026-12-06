# Final presentation script: 7:44, 3 speakers

Speakers, in order: David Chhuon-Chan (DC), Xiaoci Cao (XC), Yunxuan Li (YL)

Each speaker presents one continuous block, so there are only two hand-overs:

1. **David (slides 1-3):** introduction, system and dataset
2. **Xiaoci (slides 4-6):** methods, perspective and shadow
3. **Yunxuan (slides 7-9):** blur, all three combined, and the conclusion

| # | Slide | Speaker | Time | Ends at |
|---|---|---|---|---|
| 1 | Title | DC | 0:24 | 0:24 |
| 2 | Objective, artifacts, metrics | DC | 1:00 | 1:24 |
| 3 | Dataset | DC | 0:58 | 2:22 |
| 4 | Methods per artifact | XC | 0:32 | 2:54 |
| 5 | Perspective results | XC | 0:57 | 3:51 |
| 6 | Shadow results | XC | 0:56 | 4:47 |
| 7 | Motion blur results | YL | 0:49 | 5:36 |
| 8 | All three combined | YL | 1:15 | 6:51 |
| 9 | Conclusion | YL | 0:53 | 7:44 |

Talk time per speaker: DC 2:22, XC 2:25, YL 2:57.

The script is 929 words. At 125 words per minute, plus about 2 seconds per slide change, it runs
7:44. Rehearse with a timer: 7:40 to 7:50 leaves a margin inside the 8:00 ± 15 s limit.

---

## 1. Title (DC, 0:24)

Hi everyone. I'm David Chhuon-Chan, and together with Xiaoci Cao and Yunxuan Li, we worked on OCR
for documents photographed with a phone. Our question is how much blur, shadows and a tilted page
hurt text recognition, and how much classical image processing can win back.

## 2. Objective, artifacts and metrics (DC, 1:00)

We often photograph a receipt or a book page and expect the phone to read it. Three things usually
go wrong. If your hand moves, the image is blurred, which we model as a convolution. If something
blocks the light, a shadow darkens part of the page, like multiplying it by a lighting map. And if
you shoot at an angle, the page is tilted, which a homography describes.

Here is our system. A photo is deblurred, straightened and deshadowed, then goes into Tesseract. We
never change Tesseract's settings, so any change in accuracy comes from our preprocessing. We measure
the character error rate against the PDF text, and we tuned everything on six pages before testing
on the other twelve.

## 3. Dataset (DC, 0:58)

I took all the photos. We printed eighteen pages: paper pages, book pages, tables and receipts. I
shot each page twelve times with an iPhone under a desk lamp: once clean, three times blurred, three
times shadowed, three times tilted, at 15, 30 and 45 degrees, and twice with all three problems
together. That's 216 photos.

This chart shows the error without any processing. A clean text page is at about 1%. Blur pushes it
to 42%, shadows to 23%, tilt to 20%, and all three together to 60%. Tables are around 49% even when
clean, because Tesseract reads the columns one after another, so we report them separately. Xiaoci
will now walk you through our methods.

## 4. Methods per artifact (XC, 0:32)

Thanks, David. For each problem we followed the same plan: write down the physical model, build a
main classical method, compare it with a second one, and add one improvement for our own photos.
For perspective, we compared the page outline with Hough lines and RANSAC. For shadows, dividing out
the paper background against homomorphic filtering. And for blur, Wiener against Richardson-Lucy.

## 5. Perspective (XC, 0:57)

Perspective turned out to be the most reliable fix. Every method brings text pages from 22.5% to
about 5%, and every page improves. But the two detectors fail in different ways, as you can see. On
the left, a hard shadow makes a long straight edge, so Hough keeps only the bright half of the page.
On the right, a fold in the cloth looks like another edge, and Hough goes too far.

Our improved version takes candidates from both detectors and keeps the largest one whose four sides
really look like paper borders. That gets us to 5.2%. It also helps tables, because tilted rows make
Tesseract read a table column by column.

## 6. Shadow (XC, 0:56)

Now shadows, which is my part. A shadow only darkens the page, so any smooth lighting estimate
followed by division brings text pages from 24.7% to about 1 or 2%. The real difference is on tables:
with the plain method, four of nine table photos were still read in the wrong order.

My improved version, A-plus, first finds the page and fills everything outside it with a paper tone,
so the dark desk never affects the lighting estimate. Then every table photo drops below 6%, 2% on
average, and text pages reach 0.9%. One honest note: receipts get slightly worse, because their thin
print breaks apart. Yunxuan, over to you for blur.

## 7. Motion blur (YL, 0:49)

Thanks, Xiaoci. Blur is the hardest of the three. We estimate the blur length and direction from the
cepstrum, then undo it with Wiener or Richardson-Lucy. Both bring text pages from 43% to about 34%.
Our improvement adapts the Wiener filter to each photo's noise level, which gets us to 32.7%.

Book pages respond really well. This one goes from 43% to just 1%. Regular paper pages don't, because
real hand shake leaves a double image, not a straight streak. On synthetic straight-line blur our
estimate is almost perfect, so the limit is the model, not the estimator.

## 8. All three combined (YL, 1:15)

So what happens when a photo has all three problems? There are six possible orders for the three
fixes, and the order matters a lot. The best one follows how the image was formed: deblur, then
straighten, then remove the shadow. That takes text pages from 60.3% down to 14%, and all eleven
pages improve. With Xiaoci's A-plus, it's 13.1%.

The bad orders teach us two rules. First, convert to black and white last. Shadow removal does that,
and if it comes before deblurring, the blur estimate breaks and every letter gets doubled. Those
orders are no better than doing nothing. Second, remove the shadow after straightening. Otherwise the
whitened background hides the page border, and we found the page in only 11 of 36 photos instead of
35. And one more lesson: just chaining the best single methods gave 26%, not 14%. A pipeline has to
be tuned as a whole.

## 9. Conclusion (YL, 0:53)

To wrap up. Straightening is the most reliable fix, from 22.5% to 5.2%. For shadows, keep the
background out of the lighting estimate: text pages reach 0.9%, and tables drop from 40% to 2%. Blur
is the hardest, because real hand shake isn't a straight line. And with all three problems, order
matters more than the methods themselves: deblur, straighten, deshadow, and go black and white last.

Our study has only eighteen pages, one phone and one OCR engine. Next, we'd try more realistic blur
models and compare with deep learning. Our code, data and report are on GitHub. Thank you, and we're
happy to take questions.

---

## Likely questions (answered by the owner of the topic)

**Why didn't you use deep learning?** (Yunxuan)
"The course asked for classical methods that we can analyze step by step, and we don't have a
training set for our own photos. In the report we review learned models like DeblurGAN, BEDSR-Net
and DocUNet, and comparing against them is our next step."

**Why measure OCR error instead of image quality, like PSNR?** (Yunxuan)
"Our goal is reading the text, and a sharper-looking image can actually read worse. PSNR also needs
a perfectly aligned original, which we only have for our synthetic images."

**Are these differences statistically significant?** (Yunxuan)
"The big ones are. Every method beats no processing, the best order clearly beats the orders that go
black and white too early, and A-plus clearly helps tables. Small gaps between similar methods are
not resolved, because we only have seven test text pages."

**How did you capture the photos?** (David)
"I used one iPhone and one desk lamp for everything. For blur I moved the phone during the shot, for
shadows I blocked the lamp with my hand or an object, and for perspective I tilted the phone to 15,
30 and 45 degrees."
