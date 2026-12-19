<!--
  Licensed to the Apache Software Foundation (ASF) under one
  or more contributor license agreements.  See the NOTICE file
  distributed with this work for additional information
  regarding copyright ownership.  The ASF licenses this file
  to you under the Apache License, Version 2.0 (the
  "License"); you may not use this file except in compliance
  with the License.  You may obtain a copy of the License at

    http://www.apache.org/licenses/LICENSE-2.0

  Unless required by applicable law or agreed to in writing,
  software distributed under the License is distributed on an
  "AS IS" BASIS, WITHOUT WARRANTIES OR CONDITIONS OF ANY
  KIND, either express or implied.  See the License for the
  specific language governing permissions and limitations
  under the License.
-->
# Ossie Neo4j Converters

Converts between [Neo4j Ontology Graph Specification](https://neo4j.com/docs/ontology-graph-spec/) (OGS) models and Apache Ossie ontologies.

| Module           | Direction |
|------------------|-----------|
| `ossie_to_neo4j` | Ossie model → Neo4j model (YAML or JSON) |
| `neo4j_to_ossie` | Neo4j model (YAML or JSON) → Ossie model |

Both converters work with an `OssieOntology` from
[`apache-ossie-ontology`](../ontology/README.md), which this package depends on
and resolves from `../ontology`.

Both directions go through [LinkML](https://linkml.io/): Ossie → LinkML → Neo4j, and Neo4j → LinkML → Ossie. All steps are done by the natively-compiled [ohi LinkML](https://linkml.ohi.dev/) library, through the [`neverblink-linkml`](https://pypi.org/project/neverblink-linkml/) package. This package only provides wrappers – please file any issues [here](https://github.com/NeverBlink-OSS/ohi/issues).

The mapping and its limitations are documented in the ohi LinkML docs: [Ossie to LinkML](https://linkml.ohi.dev/docs/importers/ossie/) and [LinkML to Neo4j](https://linkml.ohi.dev/docs/generators/neo4j-ontology/) one way, [Neo4j to LinkML](https://linkml.ohi.dev/docs/importers/neo4j-ontology/) and [LinkML to Ossie](https://linkml.ohi.dev/docs/generators/ossie/) the other. The [property graph modeling guide](https://linkml.ohi.dev/docs/property-graphs/) shows the three side by side. In short:

**Ossie → Neo4j**

- Each entity type becomes a node, labelled with its name and the names of the concepts it extends.
- Each relationship to a value type becomes a property of the node, with the Neo4j type of the value type's base, such as `STRING`, `FLOAT` or `ZONED DATETIME`. Each relationship to an entity type becomes a relationship from the node, typed with the relationship's name in UPPER_SNAKE case, such as `OPERATED_BY`.
- `identify_by` becomes a key, or a `UNIQUE` constraint when it has several parts. Required relationships become `must_exist` properties or minimum counts, and `ManyToOne` a maximum count of 1. A value type that lists its allowed values becomes `one_of`.
- What Neo4j has no field for, such as the names and value ranges of value types, goes into `extensions.custom.linkml`, which the other direction reads back.
- A relationship with several roles, such as `{Flight} at {DateTime} registers {DegreesLatitude}`, becomes a node of its own, named after its concept and the relationship (`FlightRegistersLatitudeSeries`), with a relationship from the concept to it. This is also true of a relationship that looks like an edge with a property, such as `{Person} knows {Person:other} since {Date}`: it does not become a `KNOWS` relationship with a `since` property.
- `derived_by` rules and `ontology_mappings` (datasets, join paths, metrics) are dropped.

**Neo4j → Ossie**

- Models of any OGS version from 1.0.0 to 3.0.0 are read.
- Each node becomes an entity type, extending the concepts of its implied labels.
- Each property becomes a relationship to a built-in value type, such as `String`, `Integer` or `Date`. A `STRING` property with `one_of` gets a value type of its own that lists the allowed values, named after the node and the property (`MovieStatus`).
- A key becomes `identify_by`, `must_exist` and minimum counts make a relationship required, and a maximum count of 1 makes it `ManyToOne`.
- A relationship without properties becomes a relationship of the node it starts from, to the node it ends at.
- Ossie has no properties on relationships, so a relationship type with properties, such as `ACTED_IN` with `roles`, becomes an entity type of its own (`ActedIn`), with a required relationship to each end (`person`, `movie`) and one for each property (`roles`).
- Things the import does not read, such as indexes, optional labels and Neo4j types with no exact LinkML type, are reported once per kind with `warnings.warn`. Data source tables and mappings are not read.

## Prerequisites

- [uv](https://docs.astral.sh/uv/) — Python package and dependency manager

Install uv if you don't have it:

```bash
brew install uv
```

## Setup

```bash
cd neo4j
uv sync
```

## Generating / updating the lock file

`uv.lock` is produced by uv from `pyproject.toml`. Run this whenever you add or
change a dependency:

```bash
uv lock
uv sync
```

## Usage

The package is importable as `ossie_neo4j` after installation:

```python
from ossie_ontology.converter.ossie_to_spec.converter import OssieToSpecConverter
from ossie_neo4j import Neo4jToOssieConverter, OssieToNeo4jConverter

ontology = Neo4jToOssieConverter().convert_file("model.yaml")
print(OssieToSpecConverter.convert(ontology).to_ossie_yaml())

print(OssieToNeo4jConverter.convert(ontology, schema_id="https://example.org/movies"))
```

`OssieToNeo4jConverter` converts a runtime model (`convert`), an `OssieOntologyModel` (`convert_spec`) or an Ossie document on disk (`convert_file`). `schema_id` is the base IRI of the `reference` of each node, property and relationship. An Ossie ontology has no IRI of its own, so without it a placeholder built from the ontology's name is used. `output_format` is `yaml` (the default) or `json`, and `spec_version` is the OGS version to write: `v3_0_0` (the default) or `v1_1_0`. Warnings about what was dropped, in either step, are reported with `warnings.warn`.

`Neo4jToOssieConverter` reads YAML or JSON, from a string (`convert`) or a file (`convert_file`). `schema_id` is the base IRI of the concepts and relationships, which fills their `iri`; by default it is `https://example.org/` followed by the model's id. The ontology is named after the model's `name`, or its `id` when it has none. `convert_to_spec` stops at the Ossie document, and `to_model` builds the runtime model from it later.

A round trip, Ossie → Neo4j → Ossie, keeps concepts, value types (by name), relationships with one or several roles, multiplicities and keys, but does not give back exactly the same document. Concepts and relationships come back with an `iri`, a subtype repeats the `identify_by` of the concept it extends, and the role of a relationship from a concept to itself gets a name, so `{Person} knows {Person}` comes back as `{Person} knows {Person:knows}`. A verbalization made of the two concepts and words in between, such as `{Person} is called {Name}`, is lost, and the relationship comes back with one built from its name, `{Person} name {Name}`. Other verbalizations, such as `{Aircraft} has {Integer} seats`, are kept, after one built from the name.

A round trip the other way, Neo4j → Ossie → Neo4j, turns a relationship type with properties into a node: once it is an entity type in Ossie, nothing marks it as having been a relationship.

## Scripts

### `scripts/ossie_to_neo4j.py`

Converts an Ossie ontology (YAML or JSON) into a Neo4j model, printed to stdout as YAML, or as JSON with `--format json`. Warnings about what was dropped are written to stderr.

**Usage:**

```bash
uv run python scripts/ossie_to_neo4j.py path/to/ossie.yaml
# Second argument is optional, and if provided will be used as the base IRI of references:
uv run python scripts/ossie_to_neo4j.py path/to/ossie.yaml https://example.org/my-ontology
# JSON instead of YAML, for OGS 1.1.0:
uv run python scripts/ossie_to_neo4j.py --format json --spec-version v1_1_0 path/to/ossie.yaml
```

### `scripts/neo4j_to_ossie.py`

Converts a Neo4j model (YAML or JSON) into an Ossie-compliant YAML representation of it, printed to stdout. Before printing, it builds the Ossie runtime model from the document, so output that is not valid Ossie stops the run with an error. Warnings about what was not imported are written to stderr.

**Usage:**

```bash
uv run python scripts/neo4j_to_ossie.py path/to/model.yaml
# With a base IRI for the concepts and relationships:
uv run python scripts/neo4j_to_ossie.py --base-iri https://example.org/movies/ path/to/model.json
# Optionally preserve formulas as raw text during validation:
uv run python scripts/neo4j_to_ossie.py --raw-formulas path/to/model.yaml
```

## Running the tests

```bash
uv run pytest
```
