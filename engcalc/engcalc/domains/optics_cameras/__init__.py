"""optics_cameras domain: geometrical optics, camera field of view / footprint / GSD, depth of field, exposure,
image-sensor signal and noise, diffraction resolution limits, and LED / IR illumination.

Modules (all imported automatically):
    _refs.py          shared citations (one Citation per source) and verification notes
    _helpers.py       shared private helpers (sensor-size resolution, J1-free MTF, text formatting)
    geometric.py      thin lens, mirror, lensmaker / thick lens, lens systems (ABCD), Snell, critical angle,
                      Fresnel reflectance, prism deviation, tilted window / cover-glass shift, angular size
    dispersion.py     Sellmeier refractive index, Abbe number, chromatic focal shift, achromatic doublet,
                      quarter-wave AR coating, optical-fibre NA and V-number
    camera.py         field of view, focal length for a FOV, scene coverage, ground sample distance, pinhole
                      intrinsics / projection, monocular ranging, stereo depth, motion blur, video data rate,
                      lens-mount adapters, close-up / extension-tube magnification
    surveillance.py   pixels on target, IEC 62676-4 DORI distances, Johnson-criteria ranges
    dof.py            depth of field, hyperfocal distance, focus/aperture for a wanted DOF, circle of
                      confusion, depth of focus
    exposure.py       exposure value, exposure solving, reciprocity, ISO 2720 light-meter equations, f-number,
                      ND filters, flash guide number, camera equation (image illuminance), cos^4 vignetting
    sensor.py         photon energy, photons per pixel, EMVA 1288 SNR and dynamic range, Nyquist frequency,
                      spatial-frequency unit conversion (cycles/mm, cycles/pixel, LP/PH, LW/PH)
    diffraction.py    Airy disk, Rayleigh resolution, diffraction-limited MTF, diffraction vs pixel pitch,
                      Gaussian (laser) beam propagation and focusing
    illumination.py   point-source illuminance, LED beam spot, IR illuminator irradiance, lm <-> W via the CIE
                      V(lambda) table, Lambertian luminance, active-illumination signal budget, cone solid angle
    tables/*.json     sensor_formats, lens_mounts, sellmeier, cie_photopic_v, iec62676_dori, johnson_criteria
"""

DOMAIN_INFO = {
    "title": "Optics and cameras",
    "description": "Thin and thick lenses, mirrors, lens systems, refraction, Fresnel reflection, prisms, windows, "
                   "dispersion (Sellmeier, Abbe), AR coatings, fibre NA; camera field of view vs focal length and "
                   "sensor size, scene coverage, ground sample distance (GSD), pixel density / DORI / Johnson "
                   "criteria, pinhole intrinsics, stereo depth, motion blur, video data rate, lens mounts; depth "
                   "of field, hyperfocal distance, circle of confusion; exposure value, ISO 2720 metering, ND "
                   "filters, flash; image-sensor photons, SNR and dynamic range (EMVA 1288), Nyquist; Airy disk, "
                   "Rayleigh limit, diffraction MTF, Gaussian laser beams; LED / IR illumination, lux, candela, "
                   "lumens vs watts (CIE V(lambda)).",
}
