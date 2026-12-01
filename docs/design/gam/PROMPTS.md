# Gam — nguồn tạo hình và prompt

Tạo bằng **built-in imagegen**, nền alpha; không dùng CLI/FAL và không dùng lại icon/panel app. Người dùng bác v1, yêu cầu giảm chi tiết ở v2, sau đó chọn **cả A/B/C** trong `gam-directions-v3.png`, yêu cầu ba option có animation và mây luôn bay quanh bò. Hai atlas v1/v2 là bản bị loại, không đóng gói vào app.

Asset sản xuất: `apps/desktop/assets/gam/pixel.png`, `round.png`, `ink.png`. Mỗi atlas 4 cột × 3 hàng, 12 khung. App cắt frame lúc hiển thị bằng Qt; không vẽ đè/chỉnh nội dung ảnh. Mây là đồ họa đơn giản vẽ riêng bằng QPainter (pixel hoặc nét cong), quỹ đạo và animation chạy bằng timer. [Preview offline](preview.html).

## Prompt atlas A

Reference image: `gam-directions-v3.png` (approved design direction board).

```text
Reference image is an approved design direction board. Create the actual animation sprite atlas ONLY for the LEFT cow marked A (pixel cow). Preserve its character identity and crisp blocky pixel art, its chunky forehead, horns, cream-white navy patches peach muzzle, dot eyes. This is a NEW technical asset derived from approved concept A; ignore B and C. EXACT regular 4 columns x 3 rows, twelve equally spaced full-body cow frames, identical camera, size and center anchor per cell, transparent RGBA background. NO labels, NO letters, NO clouds anywhere (the cloud is rendered separately in the app). NO shadows, no background, no decorations. Keep chunky pixel steps, limited flat colors, no gradients, no smooth outlines. Whole squat calf facing right in side/three-quarter view. All frames inside their own cell with 15 percent transparent margin, never overlap. Row1: four idle loop frames neutral eyes open, gentle breath ears up, eyes closed blink, neutral. Row2: four-frame walking loop alternating short legs with slight tail swing, fixed body center. Row3: thinking head tilt; happy eyes closed little smile; concerned ears down; lifted pose dangling legs. Production spritesheet with consistent scale and exact grid. The cow stays the same pixel-art character in all twelve cells.
```

## Prompt atlas B

Reference image: `gam-directions-v3.png` (approved design direction board).

```text
Reference is approved concept board. Produce actual animation atlas ONLY for middle cow B: compact round bean-shaped game pet calf, oversized wide forehead, simple dot eyes, wide peach oval muzzle with two small nostrils, cream-white and asymmetrical navy patches, tiny horns and stumpy feet. Preserve character B identity. Ignore A/C. Flat clean shapes, smooth bold outline, no glossy effects, no gradients, no accessories. EXACT regular 4 columns x 3 rows of 12 equal cells on transparent RGBA. Exactly one complete full-body calf per cell, same camera, same scale, centered identical anchor, generous 15 percent transparent margin. NO clouds in any cell, cloud animated separately by app. NO labels, letters, background, shadows or decoration. Row1 four idle frames: neutral open eyes, breathing ears up, blink closed eyes, neutral. Row2 four smooth walk steps to right, alternating stub legs and tiny tail, body center fixed. Row3 thinking head tilt; happy smiling closed eyes; concerned ears down; picked-up legs dangling. Match original B's very wide forehead and compact chubby proportions, don't turn it into a detailed normal cow. Technical spritesheet grid with consistent scale and no overlaps.
```

## Prompt atlas C

Reference image: `gam-directions-v3.png` (approved design direction board).

```text
Reference approved concept board. Create production animation atlas ONLY of RIGHT cow C, the quirky minimalist hand-inked doodle cow. Preserve C identity: long simple droopy vertical face, tiny dot eyes, angular horns, thin irregular charcoal contour, off-white oval body with one big irregular black patch, four short thin stick legs, peach long muzzle and nostrils, low-key funny attitude. Ignore A/B. Simple flat fills, restrained hand drawn line, no shading, no accessories, no glossy rendering. EXACT regular four columns by three rows of 12 equal cells on transparent RGBA background. NO clouds anywhere: cloud is animated separately in app. No text labels letters gridlines background shadows decorative marks. One complete full-body cow in each cell, consistent camera, identical scale and central anchor, 15 percent transparent margin within every cell, no overlap. Side three-quarter view facing right. Row1 idle four frames neutral, slight breath ears up, blink eyes closed, neutral. Row2 four frames walking right with alternating simple stick legs, mild tail swing, fixed body center. Row3 thinking tilt, happy small smile, concerned lowered ears, picked up dangling legs. Preserve the deliberately odd long face and elegant doodle quality of concept C; do not turn it into generic round kawaii cow. Technical animation grid, same character in twelve poses.
```
