# Licensed to the Apache Software Foundation (ASF) under one
# or more contributor license agreements.  See the NOTICE file
# distributed with this work for additional information
# regarding copyright ownership.  The ASF licenses this file
# to you under the Apache License, Version 2.0 (the
# "License"); you may not use this file except in compliance
# with the License.  You may obtain a copy of the License at
#
#   http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing,
# software distributed under the License is distributed on an
# "AS IS" BASIS, WITHOUT WARRANTIES OR CONDITIONS OF ANY
# KIND, either express or implied.  See the License for the
# specific language governing permissions and limitations
# under the License.


"""Converter from OssieOntology (runtime semantic model) to a Neo4j Ontology
Graph Specification model.

There is no Neo4j code here. The ontology goes through LinkML, with both steps
done by `ohi_linkml` – the `neverblink-linkml` distribution, a natively
compiled LinkML implementation: Ossie -> LinkML (`load_ossie`), then
LinkML -> Neo4j (`Schema.neo4j_ontology_with_warnings`).

Pairs with neo4j_to_ossie.Neo4jToOssieConverter for the other direction."""

from __future__ import annotations

import warnings
from pathlib import Path
from typing import Literal

import ohi_linkml

from ossie.models import OssieOntologyModel
from ossie_ontology.converter.ossie_to_spec.converter import OssieToSpecConverter
from ossie_ontology.model import OssieOntology
from ossie_ontology.parser import OssieParser

OutputFormat = Literal["yaml", "json"]
SpecVersion = Literal["v1_1_0", "v3_0_0"]


class OssieToNeo4jConverter:
    """Converts an Ossie ontology into a Neo4j Ontology Graph Specification
    (OGS) model, returned as YAML or JSON text.

    Every entity type becomes a node, labelled with its name and the names of
    the concepts it extends. A relationship to a value type becomes a property
    of the node, with the Neo4j type of the value type's base (`STRING`,
    `FLOAT`, `ZONED DATETIME`, ...), and a relationship to an entity type a
    relationship from that node, typed with the relationship's name in
    UPPER_SNAKE case. `identify_by` becomes a key, or a `UNIQUE` constraint
    when it has several parts, required relationships become `must_exist`
    properties or minimum counts, and the allowed values of a value type
    become `one_of`. What Neo4j has no field for, such as the names and value
    ranges of value types, is kept under `extensions.custom.linkml`, where
    the other direction reads it back.

    A relationship with several roles, such as
    `{Flight} at {DateTime} registers {DegreesLatitude}`, becomes a node of
    its own, named after its concept and the relationship
    (`FlightRegistersLatitudeSeries`), with a relationship from the concept
    to it.

    The conversion has two steps, and losses in both are reported with
    `warnings.warn` (one `UserWarning` per kind of thing). Ossie -> LinkML
    drops datasets, join paths and metrics (`ontology_mappings`),
    `derived_by` rules and expressions LinkML cannot express. LinkML -> Neo4j
    reports what the Neo4j model cannot hold. The mapping is documented at
    https://linkml.ohi.dev/docs/importers/ossie/ and
    https://linkml.ohi.dev/docs/generators/neo4j-ontology/

        model_yaml = OssieToNeo4jConverter.convert(model)
        model_json = OssieToNeo4jConverter.convert_file("ontology.yaml", output_format="json")
    """

    @staticmethod
    def convert(
        model: OssieOntology,
        schema_id: str | None = None,
        output_format: OutputFormat = "yaml",
        spec_version: SpecVersion = "v3_0_0",
    ) -> str:
        """Convert a runtime model.

        *schema_id* is the base IRI of the `reference` of each node, property
        and relationship. An Ossie ontology carries no IRI of its own, so
        leaving it unset yields a placeholder built from the ontology's name.
        *output_format* is `yaml` or `json`. *spec_version* is the version of
        the Neo4j Ontology Graph Specification to write: `v3_0_0` (the
        default) or `v1_1_0`.
        """
        return OssieToNeo4jConverter._convert_spec(
            OssieToSpecConverter.convert(model), schema_id, output_format, spec_version
        )

    @staticmethod
    def convert_spec(
        spec: OssieOntologyModel,
        schema_id: str | None = None,
        output_format: OutputFormat = "yaml",
        spec_version: SpecVersion = "v3_0_0",
    ) -> str:
        """Convert a spec DTO, skipping the runtime model.

        The shorter path when a document was read straight off disk and never
        needed to be built out into an OssieOntology.
        """
        return OssieToNeo4jConverter._convert_spec(spec, schema_id, output_format, spec_version)

    @staticmethod
    def convert_file(
        path: str | Path,
        schema_id: str | None = None,
        output_format: OutputFormat = "yaml",
        spec_version: SpecVersion = "v3_0_0",
    ) -> str:
        """Read an Ossie document from disk, as YAML or JSON, and convert it.
        The options are those of `convert`."""
        model = OssieParser().parse(Path(path))
        return OssieToNeo4jConverter._convert_spec(
            OssieToSpecConverter.convert(model), schema_id, output_format, spec_version
        )

    @staticmethod
    def _convert_spec(
        spec: OssieOntologyModel,
        schema_id: str | None,
        output_format: OutputFormat,
        spec_version: SpecVersion,
    ) -> str:
        # Called straight from every public method, so stacklevel=3 always points
        # the warnings at the caller's code rather than at this module.
        # The schema's own lint warnings (no tree_root class, missing
        # descriptions, ...) are left out: they are about the LinkML in the
        # middle, which the caller never sees. A document that cannot be
        # imported raises SchemaConversionError.
        with ohi_linkml.load_ossie(spec.to_ossie_yaml(), schema_id=schema_id) as schema:
            # One line per kind of thing LinkML has no place for, e.g. `derived_by`.
            for warning in schema.not_imported["warnings"]:
                warnings.warn(warning, UserWarning, stacklevel=3)
            generated = schema.neo4j_ontology_with_warnings(
                format=output_format, spec_version=spec_version
            )
            # One per kind of thing the Neo4j model cannot hold, with the
            # places it was found, in the same form as the lines above.
            for warning in generated.warnings:
                places = warning["places"]
                warnings.warn(
                    f"{warning['kind']} ({len(places)}): {'; '.join(places)}",
                    UserWarning,
                    stacklevel=3,
                )
            return generated.document
