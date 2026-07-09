from setuptools import setup, find_packages

with open("README.md", "r", encoding="utf-8") as fh:
    long_description = fh.read()

with open("requirements.txt", "r", encoding="utf-8") as fh:
    requirements = [line.strip() for line in fh if line.strip() and not line.startswith("#")]

setup(
    name="acidd",
    version="1.0.0",
    author="ACIDD Contributors",
    description="Make arbitrary cuts in xy slices with binning",
    long_description=long_description,
    long_description_content_type="text/markdown",
    license="GPL-3.0-or-later",
    classifiers=[
        "License :: OSI Approved :: GNU General Public License v3 or later (GPLv3+)",
        "Programming Language :: Python :: 3.13",
    ],
    packages=find_packages(exclude=["tests", "tests.*"]),
    python_requires=">=3.13",
    install_requires=requirements,
)
