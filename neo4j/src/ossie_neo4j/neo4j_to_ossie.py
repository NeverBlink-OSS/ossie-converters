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


"""Converter from a Neo4j Ontology Graph Specification model to OssieOntology
(runtime semantic model).

`ohi_linkml` – the `neverblink-linkml` distribution – reads the model into a
LinkML schema (`load_neo4j_ontology`) and emits an Ossie document from that
(`Schema.ossie`). This module feeds the document through the existing
spec -> model conversion from `apache-ossie-ontology`, so the result is the
same OssieOntology every other Ossie converter produces.

Pairs with ossie_to_neo4j.OssieToNeo4jConverter for the other direction."""

from __future__ import annotations

import warnings
from pathlib import Path

import ohi_linkml

from ossie.models import OssieOntologyModel
from ossie_ontology.converter.spec_to_ossie.converter import SpecToOssieConverter
from ossie_ontology.model import FormulaFactory, MappingFormulaFactory, OssieOntology


class Neo4jToOssieConverter:
    """Converts a Neo4j Ontology Graph Specification (OGS) model, as YAML or
    JSON, to OssieOntology. Models of any OGS version from 1.0.0 to 3.0.0 are
    read.

    Every node becomes an entity type, extending the concepts of its implied
    labels. Every property becomes a relationship to a built-in value type
    (`String`, `Integer`, `Date`, ...), or to a value type that lists the
    allowed values for a property with `one_of`. A key becomes `identify_by`,
    `must_exist` and minimum counts make a relationship required (`requires`
    on the concept), and a maximum count of 1 makes it `ManyToOne`.

    A relationship without properties becomes a relationship of the node it
    starts from, to the node it ends at. A relationship type with properties,
    such as `ACTED_IN` with `roles`, has no counterpart in Ossie: it becomes
    an entity type of its own (`ActedIn`), with a relationship to each end
    (`person`, `movie`) and one for each property (`roles`).

    The conversion has two steps, and only losses in the first are reported.
    Neo4j -> LinkML reports what it does not read, such as indexes, optional
    labels and Neo4j types with no exact LinkML type, with `warnings.warn`
    (one `UserWarning` per kind). Data source tables and mappings are not
    read. The mapping is documented at
    https://linkml.ohi.dev/docs/importers/neo4j-ontology/ and
    https://linkml.ohi.dev/docs/generators/ossie/

    Takes the same *formula_factory* / *mapping_formula_factory* as
    SpecToOssieConverter, because it hands the spec -> model step to it. Left
    unset, SpecToOssieConverter's defaults apply and every formula is parsed.

        model = Neo4jToOssieConverter().convert_file("model.yaml")
        model = Neo4jToOssieConverter().convert(model_json)
    """

    def __init__(self, formula_factory: FormulaFactory | None = None,
                 mapping_formula_factory: MappingFormulaFactory | None = None):
        # Left as given so SpecToOssieConverter applies its own default (the
        # parsing factories).
        self._formula_factory = formula_factory
        self._mapping_formula_factory = mapping_formula_factory

    def convert(self, document: str, schema_id: str | None = None) -> OssieOntology:
        """Convert a model held in memory, as YAML or JSON.

        *schema_id* is the base IRI of the concepts and relationships, which
        fills their `iri`. By default it is `https://example.org/` followed by
        the model's id. The ontology is named after the model's `name`, or
        its `id` when it has none.
        """
        return self.to_model(self._to_spec(document, schema_id))

    def convert_file(self, path: str | Path, schema_id: str | None = None) -> OssieOntology:
        """Read a model from disk, as YAML or JSON, and convert it. The options
        are those of `convert`."""
        document = Path(path).read_text(encoding="utf-8")
        return self.to_model(self._to_spec(document, schema_id))

    def convert_to_spec(self, document: str, schema_id: str | None = None) -> OssieOntologyModel:
        """Convert a model, stopping at the spec DTO.

        The shorter path when the caller only wants to write the Ossie document
        out rather than build the runtime model; `to_model` builds it later.
        """
        return self._to_spec(document, schema_id)

    def to_model(self, spec: OssieOntologyModel) -> OssieOntology:
        """Build the runtime model from a spec DTO, such as one from
        `convert_to_spec`, with this converter's formula factories. Raises if
        the document is not valid Ossie."""
        return SpecToOssieConverter(
            formula_factory=self._formula_factory,
            mapping_formula_factory=self._mapping_formula_factory,
        ).convert(spec)

    @staticmethod
    def _to_spec(document: str, schema_id: str | None) -> OssieOntologyModel:
        # Called straight from every public method, so stacklevel=3 always
        # points the warnings at the caller's code rather than at this module.
        # No input format is passed: ohi reads both YAML and JSON.
        with ohi_linkml.load_neo4j_ontology(document, schema_id=schema_id) as schema:
            # One line per kind of thing the import does not read, e.g. indexes.
            for warning in schema.not_imported["warnings"]:
                warnings.warn(warning, UserWarning, stacklevel=3)
            # "schema" keeps what the model defines, and leaves out the
            # LinkML built-in types it imports (Int8, Float16, ...).
            return OssieOntologyModel.from_ossie_yaml(schema.ossie(
                pruning_mode="schema",
                format="yaml",
                # The concepts under `concepts`, each named by `name` (apache/ossie#850).
                ossie_version="v0_3_0_dev0_2",
            ))
