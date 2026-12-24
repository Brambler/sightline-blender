"""Added by Sightline. Blender reads an image again, and looks through every material for its users, each time its
colour space or alpha mode is set, even to what it already is. A map sets thousands, so they are only set when they differ."""


def set_space(image, name):
    if image.colorspace_settings.name != name:
        image.colorspace_settings.name = name


def set_alpha(image, mode):
    if image.alpha_mode != mode:
        image.alpha_mode = mode
