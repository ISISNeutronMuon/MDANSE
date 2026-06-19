import os
import pytest
import tempfile
from MDANSE.Framework.Converters import Converter
from MDANSE.Framework.Jobs.IJob import IJob


ALL_JOBS = [
    "HydrogenBondStatistics",
    "AreaPerMolecule",
    "AverageStructure",
    "CenterOfMassesTrajectory",
    "DistanceHistogram",
    "CurrentCorrelationFunction",
    "Density",
    "DensityOfStates",
    "DipoleAutoCorrelationFunction",
    "DynamicCoherentStructureFactor",
    "DynamicIncoherentStructureFactor",
    "Eccentricity",
    "ElasticIncoherentStructureFactor",
    "PositionPowerSpectrum",
    "GaussianDynamicIncoherentStructureFactor",
    "MeanSquareDisplacement",
    "MolecularTrace",
    "NeutronDynamicTotalStructureFactor",
    "PositionCorrelationFunction",
    "RadiusOfGyration",
    "RootMeanSquareDeviation",
    "RootMeanSquareFluctuation",
    "RotationAutocorrelation",
    "ReorientationalTimeCorrelationFunction",
    "ScatteringLengthDensityProfile",
    "SolventAccessibleSurface",
    "StructureFactorFromScatteringFunction",
    "Temperature",
    "TrajectoryEditor",
    "TrajectoryFilter",
    "VanHoveFunctionDistinct",
    "VanHoveFunctionSelf",
    "VelocityCorrelationFunction",
    "Voronoi",
    "CoordinationNumber",
    "PairDistributionFunction",
    "StaticStructureFactor",
    "StaticStructureFactor3D",
    "XRayStaticStructureFactor",
    "ASE",
    "CASTEP",
    "DCD",
    "CP2K",
    "Forcite",
    "DL_POLY",
    "ExtXYZ",
    "Gromacs",
    "LAMMPS",
    "MDAnalysis",
    "MDTraj",
    "VASP",
    "CHARMM",
    "NAMD",
    "XPLOR",
    "DFTB",
    "Infrared",
]


def test_create_template_with_the_wrong_jobname_raises_error():
    temp_name = tempfile.mktemp()
    with pytest.raises(Exception):
        IJob.create("QWERTY").save(temp_name)


def test_available_names_creates_list_of_all_possible_jobs():
    print(set(IJob.raw_names()) - set(ALL_JOBS))
    print(set(ALL_JOBS) - set(IJob.raw_names()))
    assert set(ALL_JOBS) == set(IJob.raw_names())


@pytest.mark.parametrize("jobname", ALL_JOBS)
def test_create_template_with_correct_jobname(jobname):
    temp_name = tempfile.mktemp()
    IJob.create(jobname).save(temp_name)
    assert os.path.exists(temp_name)
    assert os.path.isfile(temp_name)
    os.remove(temp_name)
