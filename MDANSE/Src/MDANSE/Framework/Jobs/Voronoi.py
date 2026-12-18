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

import numpy as np
from scipy.spatial import ConvexHull
from scipy.spatial import Voronoi as scipyVoronoi

from MDANSE.Framework.Jobs.IJob import IJob
from MDANSE.MolecularDynamics.Configuration import padded_coordinates


class VoronoiError(Exception):
    pass


@IJob.register("Voronoi")
class Voronoi(IJob):
    """Performs the Voronoi analysis of available volume per atom.

    Computes the volume of each Voronoi cell and corresponding 'neighbourhood'
    statistics for 3d systems. Voronoi diagram and convex hull are
    used as implemented in scipy.spatial module. Replicas of atoms from
    the simulation box will be included in the calculation within
    a finite distance from the box wall (given in nm).

    Voronoi analysis is another commonly-used, complementary method for
    characterising the local structure of a system.

    **Acknowledgement:**
    Gael Goret, PELLEGRINI Eric

    """

    label = "Voronoi"

    category = (
        "Analysis",
        "Structure",
    )
    PREDICTORS = ("frames",)

    ancestor = ["hdf_trajectory", "molecular_viewer"]

    settings = {}
    settings["trajectory"] = ("HDFTrajectoryConfigurator", {})
    settings["frames"] = (
        "FramesConfigurator",
        {"dependencies": {"trajectory": "trajectory"}},
    )
    settings["grouping_level"] = (
        "GroupingLevelConfigurator",
        {
            "dependencies": {
                "trajectory": "trajectory",
            }
        },
    )
    settings["pbc"] = (
        "BooleanConfigurator",
        {
            "label": "Use periodic boundary conditions",
            "tooltip": "Atoms from periodic copies of the system are considered to be blocking the available space",
            "default": True,
        },
    )
    settings["pbc_border_size"] = (
        "FloatConfigurator",
        {
            "mini": 0.0,
            "default": 0.2,
            "label": "Padding radius (nm)",
            "tooltip": "Only atoms within this distance from the unit cell wall will be included in the periodic copies",
        },
    )
    settings["output_files"] = ("OutputFilesConfigurator", {})
    settings["running_mode"] = ("RunningModeConfigurator", {})

    def initialize(self):
        super().initialize()

        self.numberOfSteps = self.configuration["frames"]["number"]

        # Will store the time.
        self._outputData.add(
            "voronoi/axes/time",
            "LineOutputVariable",
            self.configuration["frames"]["time"],
            units="ps",
        )
        self._outputData.add(
            "voronoi/axes/indices/all",
            "LineOutputVariable",
            self.trajectory.atom_indices,
            units="N/A",
        )

        self.nb_init_pts = len(self.trajectory.atom_indices)
        self.valid_indices = set(range(self.nb_init_pts))

        first_conf = self.trajectory.configuration()

        try:
            cell = first_conf.unit_cell.direct
            self.cell_param = np.array(
                [cell[0, 0], cell[1, 1], cell[2, 2]], dtype=np.float64
            )
        except Exception:
            raise VoronoiError(
                "Voronoi analysis cannot be computed if simulation box is not defined. "
                "You can add a box using TrajectoryEditor."
            ) from None

        self.dim = 3

        self._outputData.add(
            "voronoi/mean_volume/total",
            "LineOutputVariable",
            (self.numberOfSteps,),
            units="nm3",
            axis="voronoi/axes/time",
            main_result=True,
        )

        self._outputData.add(
            "voronoi/mean_neighbour_count/total",
            "LineOutputVariable",
            (self.nb_init_pts,),
            axis="voronoi/axes/indices/all",
            units="au",
        )

        self.index_per_element = self.trajectory.get_indices()

        for element_name, index_list in self.index_per_element.items():
            self._outputData.add(
                f"voronoi/axes/indices/{element_name}",
                "LineOutputVariable",
                index_list,
                units="N/A",
            )
            self._outputData.add(
                f"voronoi/volume/{element_name}",
                "SurfaceOutputVariable",
                (self.numberOfSteps, len(index_list)),
                units="nm3",
                axis=f"voronoi/axes/time|voronoi/axes/indices/{element_name}",
                main_result=True,
            )
            self._outputData.add(
                f"voronoi/neighbour_count/{element_name}",
                "SurfaceOutputVariable",
                (self.numberOfSteps, len(index_list)),
                units="au",
                axis=f"voronoi/axes/time|voronoi/axes/indices/{element_name}",
            )
            self._outputData.add(
                f"voronoi/mean_volume/{element_name}",
                "LineOutputVariable",
                (self.numberOfSteps,),
                units="nm3",
                axis="voronoi/axes/time",
                main_result=True,
            )
            self._outputData.add(
                f"voronoi/mean_neighbour_count/{element_name}",
                "LineOutputVariable",
                (len(index_list),),
                axis=f"voronoi/axes/indices/{element_name}",
                units="au",
            )

    def run_step(self, index):
        """
        Runs a single step of the job.

        @param index: the index of the step.
        @type index: int.
        """

        # This is the actual index of the frame corresponding to the loop index.
        frameIndex = self.configuration["frames"]["value"][index]

        conf = self.trajectory.configuration(frameIndex)
        unit_cell = conf._unit_cell

        if self.configuration["pbc"]["value"]:
            coords, _ = padded_coordinates(
                conf["coordinates"],
                unit_cell,
                self.configuration["pbc_border_size"]["value"],
            )
        else:
            coords = conf["coordinates"]

        voronoi_results = scipyVoronoi(coords)

        valid_region_dict = {
            point_index: voronoi_results.regions[region_index]
            for point_index, region_index in enumerate(voronoi_results.point_region)
            if (
                np.all(np.array(voronoi_results.regions[region_index]) >= 0)
                and point_index in self.valid_indices
            )
        }

        volumes = np.zeros(self.nb_init_pts)
        for point_index, region in valid_region_dict.items():
            volumes[point_index] = ConvexHull(voronoi_results.vertices[region]).volume

        region_indices, region_neighbour_count = np.unique(
            voronoi_results.ridge_points, return_counts=True
        )

        neighbour_count = np.zeros_like(volumes)
        for iter_ind, r_ind in enumerate(region_indices):
            if r_ind not in valid_region_dict:
                break
            neighbour_count[r_ind] = region_neighbour_count[iter_ind]

        return index, (volumes, neighbour_count)

    def combine(self, index, x):
        """
        @param index: the index of the step.
        @type index: int.

        @param x: the output of run_step method.
        @type x: no specific type.
        """
        volumes = x[0]
        neighbour_count = x[1]
        self._outputData["voronoi/mean_volume/total"][index] = np.mean(volumes)
        self._outputData["voronoi/mean_neighbour_count/total"][:] += neighbour_count
        for element_name, index_list in self.index_per_element.items():
            self._outputData[f"voronoi/volume/{element_name}"][index, :] = volumes[
                index_list
            ]
            self._outputData[f"voronoi/neighbour_count/{element_name}"][index, :] = (
                neighbour_count[index_list]
            )
            self._outputData[f"voronoi/mean_volume/{element_name}"][index] = np.mean(
                volumes[index_list]
            )
            self._outputData[f"voronoi/mean_neighbour_count/{element_name}"][:] += (
                neighbour_count[index_list]
            )

    def finalize(self):
        """
        Finalize the job.
        """
        self._outputData["voronoi/mean_neighbour_count/total"][:] /= self.numberOfSteps
        for element_name in self.index_per_element:
            self._outputData[f"voronoi/mean_neighbour_count/{element_name}"][:] /= (
                self.numberOfSteps
            )

        self._outputData.write(
            self.configuration["output_files"]["root"],
            self.configuration["output_files"]["formats"],
            str(self),
            self,
        )

        self.trajectory.close()
        super().finalize()
