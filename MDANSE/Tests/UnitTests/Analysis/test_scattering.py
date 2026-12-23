import os
import tempfile
from os import path

import h5py
import numpy as np
import pytest
from test_helpers.compare_hdf5 import compare_hdf5
from test_helpers.paths import CONV_DIR, RESULTS_DIR

from MDANSE.Framework.Jobs.IJob import IJob

short_traj = CONV_DIR / "short_trajectory_after_changes.mdt"
mdmc_traj = CONV_DIR / "Ar_mdmc_h5md.h5"
com_traj = CONV_DIR / "com_trajectory.mdt"
dftb_traj = CONV_DIR / "dftb.mdt"


@pytest.fixture(scope="module")
def qvector_grid():
    return (
        "GridQVectors",
        {"hrange": [0, 3, 1], "krange": [0, 3, 1], "lrange": [0, 3, 1], "q_step": 1},
    )


@pytest.fixture(scope="module")
def dcsf(tmp_path_factory):
    temp_name = tmp_path_factory.mktemp("data") / "output_dcsf"
    out_file = temp_name.with_suffix(".mda")

    parameters = {
        "atom_selection": None,
        "atom_transmutation": None,
        "frames": (0, 10, 1, 5),
        "instrument_resolution": ("Ideal", {}),
        "output_files": (temp_name, ("MDAFormat",), "INFO"),
        "q_vectors": (
            "GridQVectors",
            {"hrange": [0, 3, 1], "krange": [0, 3, 1], "lrange": [0, 3, 1], "q_step": 1},
        ),
        "running_mode": ("single-core",),
        "trajectory": short_traj,
        "weights": "b_coherent",
    }

    dcsf = IJob.create("DynamicCoherentStructureFactor")
    dcsf.run(parameters, status=True)

    yield out_file


@pytest.fixture(scope="module")
def disf(tmp_path_factory):
    temp_name = tmp_path_factory.mktemp("data") / "output_disf"
    out_file = temp_name.with_suffix(".mda")

    parameters = {
        "atom_selection": None,
        "atom_transmutation": None,
        "frames": (0, 10, 1, 5),
        "instrument_resolution": ("Ideal", {}),
        "output_files": (temp_name, ("MDAFormat",), "INFO"),
        "q_vectors": (
            "GridQVectors",
            {"hrange": [0, 3, 1], "krange": [0, 3, 1], "lrange": [0, 3, 1], "q_step": 1},
        ),
        "running_mode": ("single-core",),
        "trajectory": short_traj,
        "weights": "b_incoherent",
    }

    disf = IJob.create("DynamicIncoherentStructureFactor")
    disf.run(parameters, status=True)

    yield out_file


@pytest.mark.parametrize(
    "traj_info",
    [("short_traj", short_traj), ("mdmc_traj", mdmc_traj), ("com_traj", com_traj)],
    ids=lambda x: x[0],
)
def test_dcsf(generate_benchmarks, tmp_path, traj_info, qvector_grid):
    temp_name = tmp_path / "output"
    out_file = temp_name.with_suffix(".mda")
    log_file = temp_name.with_suffix(".log")
    text_file = tmp_path / "output_text.tar"
    result_file = RESULTS_DIR / f"dcsf_{traj_info[0]}.mda"

    if generate_benchmarks:
        temp_name = result_file.with_suffix("")

    parameters = {
        "atom_selection": None,
        "atom_transmutation": None,
        "frames": (0, 10, 1, 5),
        "instrument_resolution": ("Ideal", {}),
        "output_files": (temp_name, ("MDAFormat", "TextFormat"), "INFO"),
        "q_vectors": qvector_grid,
        "running_mode": ("single-core",),
        "trajectory": traj_info[1],
        "weights": "b_coherent",
    }

    dcsf = IJob.create("DynamicCoherentStructureFactor")
    dcsf.run(parameters, status=True)

    if generate_benchmarks:
        return

    assert out_file.is_file()
    assert log_file.is_file()
    assert text_file.is_file()

    compare_hdf5(
        out_file,
        result_file,
        ["dcsf"],
        startswith=True,
        scale_result=True,
        scale_benchmark=True,
        atol=1e-6,
        compare_axis=True,
    )


@pytest.mark.parametrize(
    "traj_info",
    [("short_traj", short_traj), ("mdmc_traj", mdmc_traj), ("com_traj", com_traj)],
    ids=lambda x: x[0],
)
def test_ccf(generate_benchmarks, tmp_path, traj_info, qvector_grid):
    temp_name = tmp_path / "output"
    out_file = temp_name.with_suffix(".mda")
    log_file = temp_name.with_suffix(".log")
    text_file = tmp_path / "output_text.tar"
    result_file = RESULTS_DIR / f"ccf_{traj_info[0]}.mda"

    if generate_benchmarks:
        temp_name = result_file.with_suffix("")

    parameters = {
        "atom_selection": None,
        "atom_transmutation": None,
        "frames": (0, 10, 1, 5),
        "instrument_resolution": ("Ideal", {}),
        "output_files": (temp_name, ("MDAFormat", "TextFormat"), "INFO"),
        "q_vectors": qvector_grid,
        "running_mode": ("single-core",),
        "trajectory": traj_info[1],
        "weights": "equal",
    }

    ccf = IJob.create("CurrentCorrelationFunction")
    ccf.run(parameters, status=True)

    if generate_benchmarks:
        return

    assert out_file.is_file()
    assert log_file.is_file()
    assert text_file.is_file()

    compare_hdf5(
        out_file,
        result_file,
        ["ccf"],
        startswith=True,
        atol=1e-6,
        compare_axis=True,
    )


def test_output_axis_preview(tmp_path, qvector_grid):
    temp_name = tmp_path / "output"

    parameters = {
        "atom_selection": None,
        "atom_transmutation": None,
        "frames": (0, 10, 1, 5),
        "instrument_resolution": ("Ideal", {}),
        "output_files": (temp_name, ("MDAFormat", "TextFormat"), "INFO"),
        "q_vectors": qvector_grid,
        "running_mode": ("single-core",),
        "trajectory": short_traj,
        "weights": "b_coherent",
    }

    dcsf = IJob.create("DynamicCoherentStructureFactor")
    dcsf.setup(parameters)
    axes = dcsf.preview_output_axis()

    print(axes)
    assert len(axes) == 2  # the main result is S(Q,w), so we need two axes


@pytest.mark.parametrize(
    "traj_info",
    [("short_traj", short_traj), ("mdmc_traj", mdmc_traj), ("com_traj", com_traj)],
    ids=lambda x: x[0],
)
def test_disf(generate_benchmarks, tmp_path, traj_info, qvector_grid):
    temp_name = tmp_path / "output"
    out_file = temp_name.with_suffix(".mda")
    log_file = temp_name.with_suffix(".log")
    text_file = tmp_path / "output_text.tar"
    result_file = RESULTS_DIR / f"disf_{traj_info[0]}.mda"

    if generate_benchmarks:
        temp_name = result_file.with_suffix("")

    parameters = {
        "atom_selection": None,
        "atom_transmutation": None,
        "frames": (0, 10, 1, 5),
        "instrument_resolution": ("Ideal", {}),
        "output_files": (temp_name, ("MDAFormat", "TextFormat"), "INFO"),
        "q_vectors": qvector_grid,
        "running_mode": ("single-core",),
        "trajectory": traj_info[1],
        "weights": "b_incoherent",
    }

    disf = IJob.create("DynamicIncoherentStructureFactor")
    disf.run(parameters, status=True)

    if generate_benchmarks:
        return

    assert out_file.is_file()
    assert log_file.is_file()
    assert text_file.is_file()

    compare_hdf5(
        out_file,
        result_file,
        ["disf"],
        startswith=True,
        scale_result=True,
        scale_benchmark=True,
        compare_axis=True,
    )


@pytest.mark.parametrize(
    "traj_info",
    [("short_traj", short_traj), ("mdmc_traj", mdmc_traj), ("com_traj", com_traj)],
    ids=lambda x: x[0],
)
def test_eisf(generate_benchmarks, tmp_path, traj_info, qvector_grid):
    temp_name = tmp_path / "output"
    out_file = temp_name.with_suffix(".mda")
    log_file = temp_name.with_suffix(".log")
    text_file = tmp_path / "output_text.tar"
    result_file = RESULTS_DIR / f"eisf_{traj_info[0]}.mda"

    if generate_benchmarks:
        temp_name = result_file.with_suffix("")

    parameters = {
        "atom_selection": None,
        "atom_transmutation": None,
        "frames": (0, 10, 1),
        "output_files": (temp_name, ("MDAFormat", "TextFormat"), "INFO"),
        "q_vectors": qvector_grid,
        "running_mode": ("single-core",),
        "trajectory": traj_info[1],
        "weights": "b_incoherent",
    }

    eisf = IJob.create("ElasticIncoherentStructureFactor")
    eisf.run(parameters, status=True)

    if generate_benchmarks:
        return

    assert out_file.is_file()
    assert log_file.is_file()
    assert text_file.is_file()

    compare_hdf5(
        out_file,
        result_file,
        ["eisf"],
        startswith=True,
        scale_result=True,
        scale_benchmark=True,
        compare_axis=True,
    )


@pytest.mark.parametrize(
    "traj_info",
    [("short_traj", short_traj), ("mdmc_traj", mdmc_traj), ("com_traj", com_traj)],
    ids=lambda x: x[0],
)
def test_gdisf(generate_benchmarks, tmp_path, traj_info):
    temp_name = tmp_path / "output"
    out_file = temp_name.with_suffix(".mda")
    log_file = temp_name.with_suffix(".log")
    text_file = tmp_path / "output_text.tar"
    result_file = RESULTS_DIR / f"gdisf_{traj_info[0]}.mda"

    if generate_benchmarks:
        temp_name = result_file.with_suffix("")

    parameters = {
        "atom_selection": None,
        "atom_transmutation": None,
        "frames": (0, 10, 1, 5),
        "instrument_resolution": ("Ideal", {}),
        "output_files": (temp_name, ("MDAFormat", "TextFormat"), "INFO"),
        "q_shells": (2.0, 12.2, 2.0),
        "running_mode": ("single-core",),
        "trajectory": traj_info[1],
        "weights": "b_incoherent",
    }

    gdisf = IJob.create("GaussianDynamicIncoherentStructureFactor")
    gdisf.run(parameters, status=True)

    if generate_benchmarks:
        return

    assert out_file.is_file()
    assert log_file.is_file()
    assert text_file.is_file()

    compare_hdf5(
        out_file,
        result_file,
        ("gdisf", "msd"),
        startswith=True,
        compare_axis=True,
    )


def test_ndtsf(generate_benchmarks, tmp_path, disf, dcsf, qvector_grid):
    temp_name = tmp_path / "output"
    out_file = temp_name.with_suffix(".mda")
    log_file = temp_name.with_suffix(".log")
    text_file = tmp_path / "output_text.tar"
    result_file = RESULTS_DIR / "ndtsf.mda"

    if generate_benchmarks:
        temp_name = result_file.with_suffix("")

    parameters = {
        "atom_selection": None,
        "atom_transmutation": None,
        "disf_input_file": disf,
        "dcsf_input_file": dcsf,
        "trajectory": short_traj,
        "output_files": (temp_name, ("MDAFormat", "TextFormat"), "INFO"),
    }

    ndtsf = IJob.create("NeutronDynamicTotalStructureFactor")
    ndtsf.run(parameters, status=True)

    if generate_benchmarks:
        return

    assert out_file.is_file()
    assert log_file.is_file()
    assert text_file.is_file()

    compare_hdf5(
        out_file,
        result_file,
        ["ndsf"],
        startswith=True,
        atol=1e-6,
        compare_axis=True,
    )


def test_ssfsf(generate_benchmarks, tmp_path, dcsf):
    temp_name = tmp_path / "output"
    out_file = temp_name.with_suffix(".mda")
    log_file = temp_name.with_suffix(".log")
    text_file = tmp_path / "output_text.tar"
    result_file = RESULTS_DIR / "sffsf_short_traj.mda"

    if generate_benchmarks:
        temp_name = result_file.with_suffix("")

    parameters = {
        "dcsf_input_file": dcsf,
        "trajectory": short_traj,
        "output_files": (temp_name, ("MDAFormat", "TextFormat"), "INFO"),
    }

    ssfsf = IJob.create("StructureFactorFromScatteringFunction")
    ssfsf.run(parameters, status=True)

    if generate_benchmarks:
        return

    assert out_file.is_file()
    assert log_file.is_file()
    assert text_file.is_file()

    compare_hdf5(
        out_file, result_file, ["ssf"], startswith=True, atol=1e-6,
        compare_axis=True
    )


@pytest.mark.parametrize(
    "traj_info",
    [("short_traj", short_traj), ("mdmc_traj", mdmc_traj), ("com_traj", com_traj)],
    ids=lambda x: x[0],
)
def test_sldp(generate_benchmarks, tmp_path, traj_info):
    temp_name = tmp_path / "output"
    out_file = temp_name.with_suffix(".mda")
    log_file = temp_name.with_suffix(".log")
    text_file = tmp_path / "output_text.tar"
    result_file = RESULTS_DIR / f"sldp_{traj_info[0]}.mda"

    if generate_benchmarks:
        temp_name = result_file.with_suffix("")

    parameters = {
        "atom_selection": None,
        "atom_transmutation": None,
        "frames": (0, 10, 1),
        "output_files": (temp_name, ("MDAFormat", "TextFormat"), "INFO"),
        "running_mode": ("single-core",),
        "trajectory": traj_info[1],
        "axis": "c",
        "dr": 0.01,
    }

    sldp = IJob.create("ScatteringLengthDensityProfile")
    sldp.run(parameters, status=True)

    if generate_benchmarks:
        return

    assert out_file.is_file()
    assert log_file.is_file()
    assert text_file.is_file()

    compare_hdf5(
        out_file,
        result_file,
        ("sldp", "dp"),
        startswith=True,
        compare_axis=True,
    )


@pytest.mark.parametrize(
    "traj_info",
    [
        ("cp2k_srtio3", CONV_DIR / "cp2k_srtio3.mdt"),
        ("CuAu_asap_10fs-step_unfiltered", CONV_DIR / "CuAu_asap_10fs-step_unfiltered.mdt"),
        ("nonorthogonal_cell", CONV_DIR / "nonorthogonal_cell.mdt")
    ],
    ids=lambda x: x[0],
)
def test_ssf3d(generate_benchmarks, tmp_path, traj_info):
    temp_name = tmp_path / "output"
    out_file = temp_name.with_suffix(".mda")
    log_file = temp_name.with_suffix(".log")
    text_file = tmp_path / "output_text.tar"
    result_file = RESULTS_DIR / f"ssf3d_{traj_info[0]}.mda"

    if generate_benchmarks:
        temp_name = result_file.with_suffix("")

    parameters = {
        "atom_selection": None,
        "atom_transmutation": None,
        "frames": (0, 10, 1),
        "output_files": (temp_name, ("MDAFormat", "TextFormat"), "INFO"),
        "q_vectors": {"n_samples": '100',
                      "q1": (1.0, 0.0, 0.0),
                      "q1_range": (-3.0, 3.0, 1.0),
                      "q2": (0.0, 1.0, 0.0),
                      "q2_range": (-3.0, 3.0, 1.0),
                      "q3": "q1 x q2",
                      "q3_range": (-3.0, 3.0, 1.0),
                      "seed": '0',
                      "supercell_used": (1, 1, 1)},
        'running_mode': ('single-core',),
        "trajectory": traj_info[1],
        "weights": "b_coherent",
    }

    sldp = IJob.create("StaticStructureFactor3D")
    sldp.run(parameters, status=True)

    if generate_benchmarks:
        return

    assert out_file.is_file()
    assert log_file.is_file()
    assert text_file.is_file()

    compare_hdf5(
        out_file,
        result_file,
        ("ssf3d", ),
        startswith=True,
        compare_axis=True,
    )


def test_dcsf_selection_discards_atoms(tmp_path, qvector_grid):
    traj_info = ("short_traj", short_traj)
    temp_name = tmp_path / "output"

    results = []
    for selection in ['{"0": {"function_name": "select_all", "operation_type": "union"},'
    '                   "1": {"function_name": "select_dummy", "operation_type": "difference"},'
    '                   "2": {"function_name": "select_atoms", "index_list": [158, 167], "operation_type": "intersection"}'
    '}',
                      '{"0": {"function_name": "select_all", "operation_type": "union"},'
                      ' "1": {"function_name": "select_dummy", "operation_type": "difference"},'
                      ' "2": {"function_name": "select_atoms", "index_list": [158, 167, 94, 351], "operation_type": "intersection"}'
                      '}']:
        parameters = {
            "atom_selection": selection,
            "atom_transmutation": None,
            "frames": (0, 10, 1, 5),
            "instrument_resolution": ("Ideal", {}),
            "output_files": (temp_name, ["FileInMemory"], "INFO"),
            "q_vectors": qvector_grid,
            "running_mode": ("single-core",),
            "trajectory": traj_info[1],
            "weights": "b_coherent",
        }

        dcsf = IJob.create("DynamicCoherentStructureFactor")
        dcsf.run(parameters, status=True)
        results.append(dcsf.results["/dcsf/s(q,f)/total"])

    two_atom_total_signal = np.sum(results[0])
    four_atom_total_signal = np.sum(results[1])
    print(two_atom_total_signal, four_atom_total_signal)

    assert four_atom_total_signal/two_atom_total_signal > 1.15


def test_ccf_with_selection(generate_benchmarks, tmp_path, qvector_grid):
    temp_name = tmp_path / "output"
    out_file = temp_name.with_suffix(".mda")
    log_file = temp_name.with_suffix(".log")
    text_file = tmp_path / "output_text.tar"
    result_file = RESULTS_DIR / f"ccf_selection_dftb.mda"

    if generate_benchmarks:
        temp_name = result_file.with_suffix("")

    selection = ('{"0": {"function_name": "select_all", "operation_type": "union"}, '
                 '"1": {"function_name": "select_dummy", "operation_type": "difference"}, '
                 '"2": {"function_name": "invert_selection"}, '
                 '"3": {"function_name": "select_atoms", "atom_types": ["H"], "operation_type": "union"}}')

    parameters = {
        "atom_selection": selection,
        "atom_transmutation": None,
        "frames": (0, 10, 1, 5),
        "instrument_resolution": ("Ideal", {}),
        "output_files": (temp_name, ("MDAFormat", "TextFormat"), "INFO"),
        "q_vectors": qvector_grid,
        "running_mode": ("single-core",),
        "trajectory": dftb_traj,
        "weights": "b_coherent",
    }

    ccf = IJob.create("CurrentCorrelationFunction")
    ccf.run(parameters, status=True)

    if generate_benchmarks:
        return

    assert out_file.is_file()
    assert log_file.is_file()
    assert text_file.is_file()

    compare_hdf5(
        out_file,
        result_file,
        ["ccf"],
        startswith=True,
        atol=1e-6,
        compare_axis=True,
    )