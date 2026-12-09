use pyo3::prelude::*;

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

#[pymodule]
fn _native(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_function(wrap_pyfunction!(batch_caste_forward, m)?)?;
    Ok(())
}
