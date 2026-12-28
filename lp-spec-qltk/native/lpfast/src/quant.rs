//! Bảng màu cho ảnh nền bản vẽ (ảnh RGB dựng từ trang PDF): gom màu về lưới 5 bit mỗi kênh, cắt hộp theo sai số lớn nhất,
//! rồi gán từng điểm ảnh qua bảng tra. Không dùng thư viện ngoài.
//!
//! Vì sao không cắt theo số điểm ảnh (median cut cổ điển): bản vẽ có nền trắng chiếm trên 95 % điểm ảnh, cắt theo số điểm
//! sẽ chia mãi vùng trắng và gộp các mức xám của nét mảnh. Ở đây hộp được chọn để cắt là hộp còn sai số bình phương lớn nhất,
//! và chỗ cắt là chỗ làm tổng sai số hai nửa nhỏ nhất dọc trục trải rộng nhất.

const SIDE: usize = 32;
const BINS: usize = SIDE * SIDE * SIDE;

#[inline]
fn key(p: &[u8]) -> usize {
    ((p[0] as usize) >> 3) << 10 | ((p[1] as usize) >> 3) << 5 | ((p[2] as usize) >> 3)
}

struct Cube {
    bins: Vec<u32>,
    n: f64,
    err: f64,
    axis: usize,
    mean: [f64; 3],
}

fn cube(bins: Vec<u32>, cnt: &[u32], sum: &[[u64; 3]]) -> Cube {
    let (mut n, mut s, mut q) = (0f64, [0f64; 3], [0f64; 3]);
    for &b in &bins {
        let c = cnt[b as usize] as f64;
        n += c;
        for a in 0..3 {
            let m = sum[b as usize][a] as f64 / c;
            s[a] += m * c;
            q[a] += m * m * c;
        }
    }
    let mean = [s[0] / n, s[1] / n, s[2] / n];
    let var = [q[0] - s[0] * mean[0], q[1] - s[1] * mean[1], q[2] - s[2] * mean[2]];
    let axis = if var[0] >= var[1] && var[0] >= var[2] { 0 } else if var[1] >= var[2] { 1 } else { 2 };
    Cube { bins, n, err: var[0] + var[1] + var[2], axis, mean }
}

/// Cắt hộp dọc trục trải rộng nhất, tại chỗ làm tổng sai số hai nửa nhỏ nhất. Hộp chỉ có một ô thì trả None.
fn split(c: Cube, cnt: &[u32], sum: &[[u64; 3]]) -> Result<(Cube, Cube), Cube> {
    if c.bins.len() < 2 {
        return Err(c);
    }
    let a = c.axis;
    let at = |b: u32| sum[b as usize][a] as f64 / cnt[b as usize] as f64;
    let mut bins = c.bins;
    bins.sort_by(|&x, &y| at(x).partial_cmp(&at(y)).unwrap_or(std::cmp::Ordering::Equal).then(x.cmp(&y)));
    let total_n = c.n;
    let total_s: f64 = bins.iter().map(|&b| sum[b as usize][a] as f64).sum();
    let (mut n1, mut s1, mut best, mut cut) = (0f64, 0f64, -1f64, 1usize);
    for (i, &b) in bins.iter().enumerate().take(bins.len() - 1) {
        n1 += cnt[b as usize] as f64;
        s1 += sum[b as usize][a] as f64;
        let (n2, s2) = (total_n - n1, total_s - s1);
        let score = s1 * s1 / n1 + s2 * s2 / n2;
        if score > best {
            best = score;
            cut = i + 1;
        }
    }
    let right = bins.split_off(cut);
    Ok((cube(bins, cnt, sum), cube(right, cnt, sum)))
}

/// Trả số màu dùng (<= colors). `palette` nhận 3 byte mỗi màu, xếp từ sáng tới tối; `index` nhận chỉ số màu của từng điểm ảnh.
pub fn quantize(rgb: &[u8], colors: usize, palette: &mut [u8], index: &mut [u8]) -> usize {
    let mut cnt = vec![0u32; BINS];
    let mut sum = vec![[0u64; 3]; BINS];
    for p in rgb.chunks_exact(3) {
        let k = key(p);
        cnt[k] += 1;
        sum[k][0] += p[0] as u64;
        sum[k][1] += p[1] as u64;
        sum[k][2] += p[2] as u64;
    }
    let used: Vec<u32> = (0..BINS as u32).filter(|&k| cnt[k as usize] > 0).collect();
    if used.is_empty() {
        return 0;
    }
    let mut cubes = vec![cube(used.clone(), &cnt, &sum)];
    let mut fixed: Vec<Cube> = Vec::new();
    while cubes.len() + fixed.len() < colors && !cubes.is_empty() {
        let mut worst = 0;
        for i in 1..cubes.len() {
            if cubes[i].err > cubes[worst].err {
                worst = i;
            }
        }
        match split(cubes.swap_remove(worst), &cnt, &sum) {
            Ok((a, b)) => {
                cubes.push(a);
                cubes.push(b);
            }
            Err(c) => fixed.push(c),
        }
    }
    cubes.append(&mut fixed);
    cubes.sort_by(|x, y| {
        let (lx, ly) = (x.mean[0] + x.mean[1] + x.mean[2], y.mean[0] + y.mean[1] + y.mean[2]);
        ly.partial_cmp(&lx).unwrap_or(std::cmp::Ordering::Equal)
    });
    let pal: Vec<[f64; 3]> = cubes.iter().map(|c| [c.mean[0].round(), c.mean[1].round(), c.mean[2].round()]).collect();
    for (i, c) in pal.iter().enumerate() {
        palette[i * 3] = c[0] as u8;
        palette[i * 3 + 1] = c[1] as u8;
        palette[i * 3 + 2] = c[2] as u8;
    }
    let mut lut = vec![0u8; BINS];
    for &b in &used {
        let c = cnt[b as usize] as f64;
        let m = [sum[b as usize][0] as f64 / c, sum[b as usize][1] as f64 / c, sum[b as usize][2] as f64 / c];
        let (mut near, mut d) = (0usize, f64::MAX);
        for (i, p) in pal.iter().enumerate() {
            let e = (m[0] - p[0]).powi(2) + (m[1] - p[1]).powi(2) + (m[2] - p[2]).powi(2);
            if e < d {
                d = e;
                near = i;
            }
        }
        lut[b as usize] = near as u8;
    }
    for (o, p) in index.iter_mut().zip(rgb.chunks_exact(3)) {
        *o = lut[key(p)];
    }
    pal.len()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn few_colours_stay_exact_and_thin_dark_lines_keep_their_own_entry() {
        // 9.990 điểm trắng, 6 điểm đen, 4 điểm đỏ: ba màu phải còn nguyên, không màu nào bị gộp vào nền
        let mut rgb = Vec::new();
        for i in 0..10_000 {
            rgb.extend_from_slice(if i % 1667 == 0 { &[0, 0, 0] } else if i % 2501 == 1 { &[208, 0, 0] } else { &[255, 255, 255] });
        }
        let (mut pal, mut idx) = (vec![0u8; 36], vec![0u8; 10_000]);
        let n = quantize(&rgb, 12, &mut pal, &mut idx);
        assert_eq!(n, 3);
        for (i, p) in rgb.chunks_exact(3).enumerate() {
            let k = idx[i] as usize * 3;
            assert_eq!(&pal[k..k + 3], p);
        }
        assert_eq!(&pal[0..3], &[255, 255, 255]);
    }

    #[test]
    fn a_grey_ramp_is_spread_over_the_whole_range() {
        let mut rgb = Vec::new();
        for v in 0..=255u8 {
            for _ in 0..(if v > 250 { 5000 } else { 3 }) {
                rgb.extend_from_slice(&[v, v, v]);
            }
        }
        let (mut pal, mut idx) = (vec![0u8; 36], vec![0u8; rgb.len() / 3]);
        let n = quantize(&rgb, 12, &mut pal, &mut idx);
        assert_eq!(n, 12);
        let worst = rgb.chunks_exact(3).zip(&idx).map(|(p, &i)| (p[0] as i32 - pal[i as usize * 3] as i32).abs()).max().unwrap();
        assert!(worst <= 20, "sai số lớn nhất {worst}");
        assert!(pal[33] < 40, "mức tối nhất {}", pal[33]);
    }
}
