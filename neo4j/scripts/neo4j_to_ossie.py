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


# Description:
#
#   This script converts a Neo4j Ontology Graph Specification (OGS) model into
#   an Ossie-compliant YAML representation of it, printed to stdout. The
#   input is a YAML or JSON file, of any OGS version from 1.0.0 to 3.0.0.
#
#   Every node becomes an entity type, every property a relationship to a
#   value type, and every relationship without properties a relationship of
#   the node it starts from. A relationship type with properties becomes an
#   entity type of its own, with a relationship to each end. Data source
#   tables and mappings are not read. The full mapping and all limitations
#   are documented at
#   https://linkml.ohi.dev/docs/importers/neo4j-ontology/ and
#   https://linkml.ohi.dev/docs/generators/ossie/
#
# Usage:
#
#   $ python neo4j_to_ossie.py [--base-iri IRI] [--raw-formulas] <path_to_model>
#
#   The concepts and relationships get an `iri` built from the base IRI,
#   by default https://example.org/ followed by the model's id.
#
#   The document is built into the Ossie runtime model before it is printed,
#   so output that is not valid Ossie stops the run with an error. That also
#   parses every formula; --raw-formulas skips parsing them.
#
# Outputs:
#
#   - stdout: The Ossie document, as YAML
#   - stderr: One warning per kind of thing the Neo4j -> LinkML step did not
#     read, such as indexes or Neo4j types without an exact LinkML type.
#
import argparse
from pathlib import Path

from ossie_ontology.model import FormulaFactory

from ossie_neo4j import Neo4jToOssieConverter

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Convert a Neo4j Ontology Graph Specification model into an Ossie ontology.")
    parser.add_argument("path", type=Path, help="Neo4j model (.yaml or .json)")
    parser.add_argument("--base-iri", help="base IRI of the concepts and relationships")
    parser.add_argument("--raw-formulas", action="store_true", help="do not parse formulas when checking the output")
    args = parser.parse_args()

    document = args.path.read_text(encoding="utf-8")
    converter = Neo4jToOssieConverter(formula_factory=FormulaFactory() if args.raw_formulas else None)
    spec = converter.convert_to_spec(document, schema_id=args.base_iri)
    # Build the runtime model only as a check: it raises if the document is
    # not valid Ossie. The document printed is the one ohi wrote.
    converter.to_model(spec)

    print(spec.to_ossie_yaml())
