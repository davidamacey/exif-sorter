# syntax=docker/dockerfile:1
FROM python:3.14-alpine@sha256:9d944bbbe74e157fd2489f44c5217fdf29c5edde90a11f1a99626570ae0ce193 AS build

WORKDIR /src
COPY pyproject.toml README.md LICENSE ./
COPY src ./src
RUN python -m venv --without-pip /opt/exif-sorter \
    && pip --python /opt/exif-sorter install --no-cache-dir .

FROM python:3.14-alpine@sha256:9d944bbbe74e157fd2489f44c5217fdf29c5edde90a11f1a99626570ae0ce193 AS runtime

LABEL org.opencontainers.image.title="EXIF Sorter" \
      org.opencontainers.image.description="Safely organize photos, videos, and audio into date folders" \
      org.opencontainers.image.authors="David A. Macey <davidamacey@gmail.com>" \
      org.opencontainers.image.source="https://github.com/davidamacey/exif-sorter" \
      org.opencontainers.image.documentation="https://davidamacey.github.io/exif-sorter/" \
      org.opencontainers.image.licenses="MIT"

# Security updates, and exiftool. The exiftool package has the command itself;
# perl-image-exiftool is only the library. pip is not needed to run the tool.
# Versions are not pinned: Alpine drops old ones, so the build would break.
# hadolint ignore=DL3018
RUN apk upgrade --no-cache \
    && apk add --no-cache exiftool \
    && pip uninstall -y --root-user-action=ignore pip

COPY --from=build /opt/exif-sorter /opt/exif-sorter

# EXIF_SORTER_CONTAINER makes the tool refuse to move files to a path that is
# not a mounted volume, where they would be lost with the container.
ENV PATH=/opt/exif-sorter/bin:$PATH \
    EXIF_SORTER_CONTAINER=1

WORKDIR /data

# Match the owner of your photos with: docker run --user "$(id -u):$(id -g)"
USER 1000:1000

ENTRYPOINT ["exif-sorter"]
CMD ["--help"]
