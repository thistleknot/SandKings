use memmap2::MmapMut;
use pyo3::prelude::*;
use std::fs::OpenOptions;

/// Batched 2-layer tanh forward pass for 32-aligned caste tensors:
/// out = tanh(tanh(x @ w1 + b1) @ w2 + b2)
#[pyfunction]
fn batch_caste_forward(
    x: Vec<Vec<f32>>,
    w1: Vec<Vec<f32>>,
    b1: Vec<f32>,
    w2: Vec<Vec<f32>>,
    b2: Vec<f32>,
) -> PyResult<Vec<Vec<f32>>> {
    let h_dim = b1.len();
    let o_dim = b2.len();
    let mut out = Vec::with_capacity(x.len());
    for row in &x {
        let mut h = vec![0.0f32; h_dim];
        for j in 0..h_dim {
            let mut acc = b1[j];
            for (i, &xv) in row.iter().enumerate() {
                acc += xv * w1[i][j];
            }
            h[j] = acc.tanh();
        }
        let mut y = vec![0.0f32; o_dim];
        for k in 0..o_dim {
            let mut acc = b2[k];
            for j in 0..h_dim {
                acc += h[j] * w2[j][k];
            }
            y[k] = acc.tanh();
        }
        out.push(y);
    }
    Ok(out)
}

/// Memory-mapped batch forward + RL adjustment over a flat float32 row buffer:
/// Each row layout (row_stride floats): [x (in_dim) | reward (1) | out (out_dim)]
/// Updates `out` in-place from shared weights (w1, b1, w2, b2) and returns mean |reward|.
#[pyfunction]
fn mmap_batch_caste_rl(
    mmap_path: &str,
    n_rows: usize,
    in_dim: usize,
    out_dim: usize,
    w1: Vec<Vec<f32>>,
    b1: Vec<f32>,
    w2: Vec<Vec<f32>>,
    b2: Vec<f32>,
) -> PyResult<f32> {
    let file = OpenOptions::new().read(true).write(true).open(mmap_path)?;
    let mut mmap = unsafe { MmapMut::map_mut(&file)? };
    let floats: &mut [f32] = bytemuck_cast_mut(&mut mmap);
    let stride = in_dim + 1 + out_dim;
    let h_dim = b1.len();
    let mut r_sum = 0.0f32;
    for r_idx in 0..n_rows {
        let base = r_idx * stride;
        if base + stride > floats.len() {
            break;
        }
        let mut h = vec![0.0f32; h_dim];
        for j in 0..h_dim {
            let mut acc = b1[j];
            for i in 0..in_dim {
                acc += floats[base + i] * w1[i][j];
            }
            h[j] = acc.tanh();
        }
        r_sum += floats[base + in_dim].abs();
        for k in 0..out_dim {
            let mut acc = b2[k];
            for j in 0..h_dim {
                acc += h[j] * w2[j][k];
            }
            floats[base + in_dim + 1 + k] = acc.tanh();
        }
    }
    mmap.flush()?;
    Ok(if n_rows > 0 { r_sum / (n_rows as f32) } else { 0.0 })
}

#[pyfunction]
fn mmap_batch_caste_n_steps(
    mmap_path: &str,
    n_steps: usize,
    n_rows: usize,
    in_dim: usize,
    out_dim: usize,
    w1_flat: Vec<f32>,
    b1: Vec<f32>,
    mut w2_flat: Vec<f32>,
    b2: Vec<f32>,
    lr: f32,
) -> PyResult<f32> {
    let h_dim = b1.len();
    if w1_flat.len() < in_dim * h_dim
        || w2_flat.len() < h_dim * out_dim
        || b2.len() < out_dim
    {
        return Err(pyo3::exceptions::PyValueError::new_err(
            "weight/bias dimension mismatch",
        ));
    }
    let file = OpenOptions::new().read(true).write(true).open(mmap_path)?;
    let mut mmap = unsafe { MmapMut::map_mut(&file)? };
    let floats: &mut [f32] = bytemuck_cast_mut(&mut mmap);
    let stride = in_dim + 1 + out_dim;
    let mut h = vec![0.0f32; h_dim];
    let mut last_mean_r = 0.0f32;
    for _step in 0..n_steps {
        let mut r_sum = 0.0f32;
        for r_idx in 0..n_rows {
            let base = r_idx * stride;
            if base + stride > floats.len() {
                break;
            }
            for j in 0..h_dim {
                let mut acc = b1[j];
                for i in 0..in_dim {
                    acc += floats[base + i] * w1_flat[i * h_dim + j];
                }
                h[j] = acc.tanh();
            }
            let reward = floats[base + in_dim];
            r_sum += reward.abs();
            for k in 0..out_dim {
                let mut acc = b2[k];
                for j in 0..h_dim {
                    acc += h[j] * w2_flat[j * out_dim + k];
                }
                let out_k = acc.tanh();
                floats[base + in_dim + 1 + k] = out_k;
                if lr != 0.0 {
                    let delta = lr * reward * out_k;
                    for j in 0..h_dim {
                        w2_flat[j * out_dim + k] += delta * h[j];
                    }
                }
            }
        }
        last_mean_r = if n_rows > 0 {
            r_sum / (n_rows as f32)
        } else {
            0.0
        };
    }
    mmap.flush()?;
    Ok(last_mean_r)
}

fn bytemuck_cast_mut(bytes: &mut [u8]) -> &mut [f32] {
    let len = bytes.len() / std::mem::size_of::<f32>();
    unsafe { std::slice::from_raw_parts_mut(bytes.as_mut_ptr() as *mut f32, len) }
}

#[pymodule]
fn _native(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_function(wrap_pyfunction!(batch_caste_forward, m)?)?;
    m.add_function(wrap_pyfunction!(mmap_batch_caste_rl, m)?)?;
    m.add_function(wrap_pyfunction!(mmap_batch_caste_n_steps, m)?)?;
    Ok(())
}
