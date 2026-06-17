from setuptools import find_packages, setup


setup(
    name="mcfaithful",
    version="0.1.0",
    description="Find cheap McDonald's related Xianyu deal links.",
    packages=find_packages("src"),
    package_dir={"": "src"},
    install_requires=["playwright>=1.44.0"],
    entry_points={
        "console_scripts": [
            "mcfaithful=mcfaithful.cli:main",
            "mcfaithful-login=mcfaithful.login:main",
            "mcfaithful-web=mcfaithful.web:main",
        ]
    },
    python_requires=">=3.9",
)
