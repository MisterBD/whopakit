#!/bin/bash
# Inputs of the map of Europe (open licences). Usage: bash download.sh DOWNLOAD_DIR
set -e
DL="${1:?usage: download.sh DOWNLOAD_DIR}"
mkdir -p "$DL"
cd "$DL"
# GeoNames populated places with 500+ inhabitants, CC BY 4.0
[ -s cities500.zip ] || curl -sSfL -o cities500.zip https://download.geonames.org/export/dump/cities500.zip
# GeoNames postal codes, CC BY 4.0
[ -s postal-allCountries.zip ] || curl -sSfL -o postal-allCountries.zip https://download.geonames.org/export/zip/allCountries.zip
# Natural Earth admin 0 countries 1:50m, public domain
[ -s ne_50m_admin_0_countries.geojson ] || curl -sSfL -o ne_50m_admin_0_countries.geojson https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson/ne_50m_admin_0_countries.geojson
mkdir -p geonames
unzip -o -q cities500.zip -d geonames
unzip -o -q postal-allCountries.zip -d geonames/postal
ls -la "$DL" geonames geonames/postal
