import numpy as np

from resilient_roots.models.gp import env_means, solve, within_env_r


def test_env_means():
    mu, c = env_means(np.array([1.0, 3.0, 10.0]), np.array([0, 0, 2]), 3)
    assert mu[0] == 2 and np.isnan(mu[1]) and mu[2] == 10
    assert c.tolist() == [2, 0, 1]


def test_ridge_solve_recovers_coefficients_with_small_penalty():
    rng = np.random.default_rng(0)
    X = rng.normal(size=(500, 5))
    b = np.array([1.0, -2.0, 0.5, 0.0, 3.0])
    y = X @ b + rng.normal(0, 0.01, 500)
    est = solve(X.T @ X, X.T @ y, np.full(5, 1e-6))
    assert np.allclose(est, b, atol=0.01)


def test_within_env_r_ignores_env_level_offsets():
    rng = np.random.default_rng(1)
    e = np.repeat(np.arange(3), 30)
    g = rng.normal(size=90)
    y = g + np.array([0, 5, 10])[e]
    r, n = within_env_r(y, g, e)
    assert n == 3 and r > 0.999
