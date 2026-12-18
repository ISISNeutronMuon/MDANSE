#    This file is part of MDANSE.
#
#    MDANSE is free software: you can redistribute it and/or modify
#    it under the terms of the GNU General Public License as published by
#    the Free Software Foundation, either version 3 of the License, or
#    (at your option) any later version.
#
#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU General Public License for more details.
#
#    You should have received a copy of the GNU General Public License
#    along with this program.  If not, see <https://www.gnu.org/licenses/>.
#
from __future__ import annotations

import itertools as it
from collections import Counter

import numpy as np
from scipy import fft
from scipy.integrate import cumulative_trapezoid

from MDANSE.MolecularDynamics.Analysis import scipy_cross_correlate
from MDANSE.Framework.Jobs.IJob import IJob
from MDANSE.Mathematics.Geometry import moment_of_inertia
from MDANSE.Mathematics.Signal import differentiate


def quaternion_multiply(q2, q1):
    w2, x2, y2, z2 = q2
    w1, x1, y1, z1 = q1
    return np.array(
        [
            w2 * w1 - x2 * x1 - y2 * y1 - z2 * z1,
            w2 * x1 + x2 * w1 + y2 * z1 - z2 * y1,
            w2 * y1 - x2 * z1 + y2 * w1 + z2 * x1,
            w2 * z1 + x2 * y1 - y2 * x1 + z2 * w1,
        ]
    )


def rotation_matrix(q):
    """Rotation matrix from quaternions, G. Chevrot (2013) Eq. (25).

    Parameters
    ----------
    q : np.array
        Array of quaternions for each time step.

    Returns
    -------
    np.array
        Rotation matrices for each time step.

    References
    ----------
    .. [1] Chevrot, G., Hinsen, K., & Kneller, G. R. (2013).
       J. Chem. Phys., 139, 154110. https://doi.org/10.1063/1.4823996
    """
    q0, q1, q2, q3 = q[:, 0], q[:, 1], q[:, 2], q[:, 3]
    rot = np.zeros((len(q), 3, 3))
    rot[:, 0, 0] = q0**2 + q1**2 - q2**2 - q3**2
    rot[:, 0, 1] = 2 * (-q0 * q3 + q1 * q2)
    rot[:, 0, 2] = 2 * (q0 * q2 + q1 * q3)
    rot[:, 1, 0] = 2 * (q0 * q3 + q1 * q2)
    rot[:, 1, 1] = q0**2 + q2**2 - q1**2 - q3**2
    rot[:, 1, 2] = 2 * (-q0 * q1 + q2 * q3)
    rot[:, 2, 0] = 2 * (-q0 * q2 + q1 * q3)
    rot[:, 2, 1] = 2 * (q0 * q1 + q2 * q3)
    rot[:, 2, 2] = q0**2 + q3**2 - q1**2 - q2**2
    return rot


def msd_cross_terms(coords, n_configs, n_frames):
    fast_len = fft.next_fast_len(coords.shape[0])

    u = fft.rfft(coords, n=fast_len, axis=0)
    v = fft.rfft(coords[:n_configs], n=fast_len, axis=0)
    w = fft.rfft(np.ones(n_configs), n=fast_len)

    msds = []
    for i, j in it.combinations_with_replacement(range(coords.shape[-1]), 2):
        xty0 = (
            fft.irfft(u[:, i] * v[:, j].conj(), n=fast_len, axis=0)[:n_frames]
            / n_configs
        )
        ytx0 = (
            fft.irfft(u[:, j] * v[:, i].conj(), n=fast_len, axis=0)[:n_frames]
            / n_configs
        )
        uv = fft.rfft(coords[:, i] * coords[:, j], n=fast_len, axis=0)
        xtyt = fft.irfft(uv * w.conj(), n=fast_len, axis=0)[:n_frames] / n_configs
        msds.append(xtyt[0] + xtyt - xty0 - ytx0)

    return msds


@IJob.register("RigidBodyDynamicsAnalysis")
class RigidBodyDynamicsAnalysis(IJob):
    """Calculates the rigid body velocity correlation function and means square displacement
    for a system of molecules."""

    enabled = True

    label = "Rigid Body Velocity Correlation Function"

    category = (
        "Analysis",
        "Dynamics",
    )
    PREDICTORS = ("frames",)

    ancestor = ["hdf_trajectory", "molecular_viewer"]

    settings = {}
    settings["trajectory"] = ("HDFTrajectoryConfigurator", {})
    settings["frames"] = (
        "CorrelationFramesConfigurator",
        {"dependencies": {"trajectory": "trajectory"}},
    )
    settings["derivative_order"] = (
        "DerivativeOrderConfigurator",
        {
            "label": "Order of the derivative used to determine "
            "the rigid body velocities",
            "dependencies": {"frames": "frames"},
        },
    )
    settings["axis_frame"] = (
        "AxisFrameSelectionConfigurator",
        {
            "default": None,
            "label": "Generates a molecular axis frame for each molecule.",
            "dependencies": {"trajectory": "trajectory"},
        },
    )
    settings["output_files"] = ("OutputFilesConfigurator", {})
    settings["running_mode"] = ("RunningModeConfigurator", {})

    def initialize(self):
        super().initialize()

        self.chemical_system = self.configuration["trajectory"][
            "instance"
        ].chemical_system

        self.masses = {
            atom_index: self.trajectory.get_atom_property(
                self.chemical_system.atom_list[atom_index], "atomic_weight"
            )
            for atom_index in self.trajectory.atom_indices
        }

        self.axis_config = self["axis_frame"]
        self.selected_molecules = list(self.axis_config["molecules"].keys())

        self.grouped_names = []
        self.grouped_indices = []
        for cluster_name in self.chemical_system.clusters:
            if cluster_name not in self.selected_molecules:
                continue
            for cluster in self.chemical_system.clusters[cluster_name]:
                self.grouped_names.append(cluster_name)
                self.grouped_indices.append(cluster)

        self.numberOfSteps = len(self.grouped_names)
        self.n_molecules = Counter(self.grouped_names)

        self.frames_number = self.configuration["frames"]["number"]
        self.n_frames = self.configuration["frames"]["n_frames"]
        self.n_configs = self.configuration["frames"]["n_configs"]

        self._outputData.add(
            "rbvcf/axes/time",
            "LineOutputVariable",
            self.configuration["frames"]["duration"],
            units="ps",
        )

        self._components = [("tt", "com_iso"), ("rr", "ang_iso")]
        for (a, i), (b, j) in it.combinations_with_replacement(
            [("t", "x"), ("t", "y"), ("t", "z"), ("r", "x"), ("r", "y"), ("r", "z")], 2
        ):
            self._components.append((f"{a}{b}", f"{i}{j}"))

        for mol_name in self.n_molecules:
            for i, j in self._components:
                if i == "tt":
                    units = "nm2/ps2"
                elif i == "tr":
                    units = "nm rad/ps2"
                else:
                    units = "rad2/ps2"
                self._outputData.add(
                    f"rbvcf/{mol_name}/vcf/lab/{i}/{j}",
                    "LineOutputVariable",
                    (self.configuration["frames"]["n_frames"],),
                    axis="rbvcf/axes/time",
                    units=units,
                    main_result=j == "com_iso",
                )
                self._outputData.add(
                    f"rbvcf/{mol_name}/vcf/mol/{i}/{j}",
                    "LineOutputVariable",
                    (self.configuration["frames"]["n_frames"],),
                    axis="rbvcf/axes/time",
                    units=units,
                )
                if i == "tt":
                    units = "nm2"
                elif i == "tr":
                    units = "nm rad"
                else:
                    units = "rad2"
                self._outputData.add(
                    f"rbvcf/{mol_name}/msd/lab/{i}/{j}",
                    "LineOutputVariable",
                    (self.configuration["frames"]["n_frames"],),
                    axis="rbvcf/axes/time",
                    units=units,
                    main_result=j == "com_iso",
                )
                self._outputData.add(
                    f"rbvcf/{mol_name}/msd/mol/{i}/{j}",
                    "LineOutputVariable",
                    (self.configuration["frames"]["n_frames"],),
                    axis="rbvcf/axes/time",
                    units=units,
                )

    def run_step(self, index: int) -> tuple[int, tuple]:
        """Runs a single step of the job.

        Results labelled 'lab' are expressed in the axes of the MD
        trajectory. Results labelled 'mol' are expressed in the
        molecule-fixed frame. Note that this is slightly different to
        G. Chevrot (2013) where apparently for the lab frame they use
        the MOI axis for the molecule at t=0.

        Parameters
        ----------
        index : int
            The index of the molecule.

        Returns
        -------
        tuple[int, Tuple]
            Job index and a tuple of the results.

        References
        ----------
        .. [1] Chevrot, G., Hinsen, K., & Kneller, G. R. (2013).
           J. Chem. Phys., 139, 154110. https://doi.org/10.1063/1.4823996
        .. [2] Kneller, G. R. (1991). Molecular Simulation, 7(1-2), 113-119.
           https://doi.org/10.1080/08927029108022453
        """
        mol_name = self.grouped_names[index]
        atm_idxs = self.grouped_indices[index]
        masses = np.array([self.masses[atm_idx] for atm_idx in atm_idxs])
        first = self.configuration["frames"]["first"]
        last = self.configuration["frames"]["last"] + 1
        step = self.configuration["frames"]["step"]
        coords = self.trajectory.read_atomic_trajectory_many(
            atm_idxs,
            first=first,
            last=last,
            step=step,
            fractional_coordinates=True,
        )
        if self.trajectory.unit_cell(first) is not None:
            # read_atomic_trajectory_many only removes the jumps of each
            # atom in time, so a molecule that is split across the
            # periodic boundary in the first frame would stay split in
            # every frame. Make the molecule whole in the first frame
            # and shift all frames of each atom by the same lattice vector.
            coords -= np.round(coords[0] - coords[0, 0])
            coords = self.trajectory.to_absolute_coordinates(coords, first, last, step)

        coords = coords - np.average(coords[0], weights=masses, axis=0)
        r_com_lab = np.average(coords, weights=masses, axis=1)
        r_int = coords - r_com_lab[:, np.newaxis, :]

        anchor_0, anchor_1, anchor_2, moi = self.axis_config["molecules"][mol_name]
        mole_int_0 = r_int[0]

        anchor_0 = np.zeros(3) if anchor_0 == "COM" else mole_int_0[anchor_0]
        anchor_1 = mole_int_0[anchor_1]
        anchor_2 = mole_int_0[anchor_2]

        # molecular axis frame
        x = anchor_1 - anchor_0
        x = x / np.linalg.norm(x)
        z = np.cross(x, anchor_2 - anchor_0)
        z = z / np.linalg.norm(z)
        y = np.cross(z, x)
        axis_frame = np.vstack([x, y, z])

        if moi:
            moi = moment_of_inertia(mole_int_0, np.zeros(3), masses)
            _, e_vecs = np.linalg.eigh(moi)

            moi_x = e_vecs[:, 2]
            moi_z = e_vecs[:, 0]

            # eigenvector signs are arbitrary, align to the molecular axis it
            # overlaps the most
            overlaps = axis_frame @ moi_x
            moi_x = moi_x if overlaps[np.argmax(np.abs(overlaps))] >= 0 else -moi_x
            overlaps = axis_frame @ moi_z
            moi_z = moi_z if overlaps[np.argmax(np.abs(overlaps))] >= 0 else -moi_z

            x, z = moi_x, moi_z
            y = np.cross(z, x)
            axis_frame = np.vstack([x, y, z])

        # similar to G. Chevrot (2013) Eq. (22) to (24) except we
        # find the incremental quaternion from steps r(n) to r(n+1)
        # then do a cumulative quaternion multiplication to get the
        # actual quaternion coordinate
        r_sq = np.einsum("a,tai,tai->t", masses, r_int[1:], r_int[1:]) + np.einsum(
            "a,tai,tai->t", masses, r_int[:-1], r_int[:-1]
        )
        c = 2 * np.einsum("a,tai,taj->tij", masses, r_int[1:], r_int[:-1])

        # G. R. Keller (1991) Eq. 40
        m = np.zeros((self.frames_number - 1, 4, 4))
        m[:, 0, 0] = r_sq - c[:, 0, 0] - c[:, 1, 1] - c[:, 2, 2]
        m[:, 0, 1] = c[:, 1, 2] - c[:, 2, 1]
        m[:, 0, 2] = -c[:, 0, 2] + c[:, 2, 0]
        m[:, 0, 3] = c[:, 0, 1] - c[:, 1, 0]
        m[:, 1, 1] = r_sq - c[:, 0, 0] + c[:, 1, 1] + c[:, 2, 2]
        m[:, 1, 2] = -c[:, 0, 1] - c[:, 1, 0]
        m[:, 1, 3] = -c[:, 0, 2] - c[:, 2, 0]
        m[:, 2, 2] = r_sq + c[:, 0, 0] - c[:, 1, 1] + c[:, 2, 2]
        m[:, 2, 3] = -c[:, 1, 2] - c[:, 2, 1]
        m[:, 3, 3] = r_sq + c[:, 0, 0] + c[:, 1, 1] - c[:, 2, 2]

        m[:, 1, 0] = m[:, 0, 1]
        m[:, 2, 0] = m[:, 0, 2]
        m[:, 3, 0] = m[:, 0, 3]
        m[:, 2, 1] = m[:, 1, 2]
        m[:, 3, 1] = m[:, 1, 3]
        m[:, 3, 2] = m[:, 2, 3]

        # G. R. Keller (1991) Eq. 26
        _e_vals, e_vecs = np.linalg.eigh(m)
        quat_inc = e_vecs[:, :, 0].copy()

        quat = np.zeros((self.frames_number, 4))
        quat[0, 0] = 1.0
        for n in range(self.frames_number - 1):
            quat[n + 1] = quaternion_multiply(quat_inc[n], quat[n])
            quat[n + 1] /= np.linalg.norm(quat[n + 1])  # stop drift

        # make a quaternion trajectory sign-continuous, q and -q are
        # the same rotation.
        s = np.sign(np.einsum("ti,ti->t", quat[1:], quat[:-1]))
        s[s == 0] = 1.0
        quat[1:] *= np.cumprod(s)[:, None]
        if quat[0, 0] < 0:
            quat *= -1.0

        order = self.configuration["derivative_order"]["value"]
        v_com_lab = np.zeros_like(r_com_lab)
        for axis in range(3):
            v_com_lab[:, axis] = differentiate(
                r_com_lab[:, axis],
                dt=self.configuration["frames"]["time_step"],
                order=order,
            )

        # G. Chevrot (2013) Eq. (27)
        rot_mat = rotation_matrix(quat)
        v_com_mol = np.einsum("tij,ti->tj", rot_mat, v_com_lab) @ axis_frame.T

        v_quat = np.zeros_like(quat)
        for axis in range(4):
            v_quat[:, axis] = differentiate(
                quat[:, axis],
                dt=self.configuration["frames"]["time_step"],
                order=order,
            )

        # G. Chevrot (2013) Eq. (29)
        q_mat = np.zeros((self.frames_number, 3, 4))
        q_mat[:, 0, 0] = -quat[:, 1]
        q_mat[:, 0, 1] = quat[:, 0]
        q_mat[:, 0, 2] = -quat[:, 3]
        q_mat[:, 0, 3] = quat[:, 2]
        q_mat[:, 1, 0] = -quat[:, 2]
        q_mat[:, 1, 1] = quat[:, 3]
        q_mat[:, 1, 2] = quat[:, 0]
        q_mat[:, 1, 3] = -quat[:, 1]
        q_mat[:, 2, 0] = -quat[:, 3]
        q_mat[:, 2, 1] = -quat[:, 2]
        q_mat[:, 2, 2] = quat[:, 1]
        q_mat[:, 2, 3] = quat[:, 0]
        q_mat = 2 * q_mat
        v_ang_lab = np.einsum("tij,tj->ti", q_mat, v_quat)

        # G. Chevrot (2013) Eq. (30)
        q_mat[:, 0, 2] = 2 * quat[:, 3]
        q_mat[:, 0, 3] = -2 * quat[:, 2]
        q_mat[:, 1, 1] = -2 * quat[:, 3]
        q_mat[:, 1, 3] = 2 * quat[:, 1]
        q_mat[:, 2, 1] = 2 * quat[:, 2]
        q_mat[:, 2, 2] = -2 * quat[:, 1]
        v_ang_mol = np.einsum("tij,tj->ti", q_mat, v_quat) @ axis_frame.T

        vcf_lab = scipy_cross_correlate(
            np.concatenate((v_com_lab, v_ang_lab), axis=-1),
            self.n_configs,
            self.n_frames,
        )
        vcf_mol = scipy_cross_correlate(
            np.concatenate((v_com_mol, v_ang_mol), axis=-1),
            self.n_configs,
            self.n_frames,
        )

        r_ang_lab = cumulative_trapezoid(
            v_ang_lab,
            dx=self.configuration["frames"]["time_step"],
            axis=0,
            initial=0.0,
        )
        r_com_mol = cumulative_trapezoid(
            v_com_mol,
            dx=self.configuration["frames"]["time_step"],
            axis=0,
            initial=0.0,
        )
        r_ang_mol = cumulative_trapezoid(
            v_ang_mol,
            dx=self.configuration["frames"]["time_step"],
            axis=0,
            initial=0.0,
        )
        msd_lab = msd_cross_terms(
            np.concatenate((r_com_lab, r_ang_lab), axis=-1),
            self.n_configs,
            self.n_frames,
        )
        msd_mol = msd_cross_terms(
            np.concatenate((r_com_mol, r_ang_mol), axis=-1),
            self.n_configs,
            self.n_frames,
        )

        return index, (vcf_lab, vcf_mol, msd_lab, msd_mol, mol_name)

    def combine(self, index: int, x: tuple):
        vcf_lab, vcf_mol, msd_lab, msd_mol, mol_name = x
        n_molecules = self.n_molecules[mol_name]

        self._outputData[f"rbvcf/{mol_name}/vcf/lab/tt/com_iso"] += (
            vcf_lab[0] + vcf_lab[6] + vcf_lab[11]
        ) / (3 * n_molecules)
        self._outputData[f"rbvcf/{mol_name}/vcf/lab/rr/ang_iso"] += (
            vcf_lab[15] + vcf_lab[18] + vcf_lab[20]
        ) / (3 * n_molecules)

        self._outputData[f"rbvcf/{mol_name}/vcf/mol/tt/com_iso"] += (
            vcf_mol[0] + vcf_mol[6] + vcf_mol[11]
        ) / (3 * n_molecules)
        self._outputData[f"rbvcf/{mol_name}/vcf/mol/rr/ang_iso"] += (
            vcf_mol[15] + vcf_mol[18] + vcf_mol[20]
        ) / (3 * n_molecules)

        self._outputData[f"rbvcf/{mol_name}/msd/lab/tt/com_iso"] += (
            msd_lab[0] + msd_lab[6] + msd_lab[11]
        ) / (3 * n_molecules)
        self._outputData[f"rbvcf/{mol_name}/msd/lab/rr/ang_iso"] += (
            msd_lab[15] + msd_lab[18] + msd_lab[20]
        ) / (3 * n_molecules)

        self._outputData[f"rbvcf/{mol_name}/msd/mol/tt/com_iso"] += (
            msd_mol[0] + msd_mol[6] + msd_mol[11]
        ) / (3 * n_molecules)

        self._outputData[f"rbvcf/{mol_name}/msd/mol/rr/ang_iso"] += (
            msd_mol[15] + msd_mol[18] + msd_mol[20]
        ) / (3 * n_molecules)

        for i, ((a, j), (b, k)) in enumerate(
            it.combinations_with_replacement(
                [
                    ("t", "x"),
                    ("t", "y"),
                    ("t", "z"),
                    ("r", "x"),
                    ("r", "y"),
                    ("r", "z"),
                ],
                2,
            )
        ):
            self._outputData[f"rbvcf/{mol_name}/vcf/lab/{a}{b}/{j}{k}"] += (
                vcf_lab[i] / n_molecules
            )
            self._outputData[f"rbvcf/{mol_name}/vcf/mol/{a}{b}/{j}{k}"] += (
                vcf_mol[i] / n_molecules
            )
            self._outputData[f"rbvcf/{mol_name}/msd/lab/{a}{b}/{j}{k}"] += (
                msd_lab[i] / n_molecules
            )
            self._outputData[f"rbvcf/{mol_name}/msd/mol/{a}{b}/{j}{k}"] += (
                msd_mol[i] / n_molecules
            )

    def finalize(self):
        self._outputData.write(
            self.configuration["output_files"]["root"],
            self.configuration["output_files"]["formats"],
            str(self),
            self,
        )

        self.trajectory.close()
        super().finalize()
