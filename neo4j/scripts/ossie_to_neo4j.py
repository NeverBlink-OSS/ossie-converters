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
#   This script converts an Ossie ontology into a Neo4j Ontology Graph
#   Specification (OGS) model, printed to stdout as YAML or JSON. The input is
#   a single Ossie document, as YAML or JSON.
#
#   The conversion goes through LinkML. Entity types become nodes,
#   relationships to value types become properties, relationships to entity
#   types become relationships, and `identify_by` becomes a key or a UNIQUE
#   constraint. 'ontology_mappings' (datasets, join paths, metrics) and
#   'derived_by' rules are lost. The full mapping and all limitations are
#   documented at
#   https://linkml.ohi.dev/docs/importers/ossie/ and
#   https://linkml.ohi.dev/docs/generators/neo4j-ontology/
#
# Usage:
#
#   $ python ossie_to_neo4j.py [--format yaml|json] [--spec-version v3_0_0|v1_1_0] <path_to_ossie_document> [base_iri]
#
#   An Ossie ontology carries no IRI of its own, so the `reference` of each
#   node, property and relationship is built from a placeholder based on the
#   ontology's name unless a base IRI is given here.
#
# Outputs:
#
#   - stdout: The Neo4j model, as YAML (default) or JSON
#   - stderr: One warning per kind of thing that was dropped, such as
#     `derived_by` rules or ontology mappings.
#
import argparse
from pathlib import Path

from ossie_neo4j import OssieToNeo4jConverter

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Convert an Ossie ontology into a Neo4j Ontology Graph Specification model.")
    parser.add_argument("path", type=Path, help="Ossie document (.yaml or .json)")
    parser.add_argument("base_iri", nargs="?", help="base IRI of the references of nodes, properties and relationships")
    parser.add_argument("--format", choices=["yaml", "json"], default="yaml", help="serialization of the output (default: yaml)")
    parser.add_argument("--spec-version", choices=["v3_0_0", "v1_1_0"], default="v3_0_0", help="version of the Neo4j Ontology Graph Specification to write (default: v3_0_0)")
    args = parser.parse_args()

    print(OssieToNeo4jConverter.convert_file(
        args.path, schema_id=args.base_iri, output_format=args.format, spec_version=args.spec_version
    ))
