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


"""Tests for OssieToNeo4jConverter and Neo4jToOssieConverter.

The Neo4j and the Ossie documents are made by ohi LinkML, so these tests do
not pin their exact text. They check the parts this package is responsible
for (options, warnings, the entry points, the spec -> model step) and the
shape of the mapping in both directions, reading the Neo4j models back as
plain YAML or JSON."""

from __future__ import annotations

import json
import warnings
from pathlib import Path

import ohi_linkml
import pytest
import yaml

from ossie.models import OssieOntologyModel
from ossie_ontology.converter.ossie_to_spec.converter import OssieToSpecConverter
from ossie_ontology.model import FormulaFactory, OssieOntology

from ossie_neo4j import Neo4jToOssieConverter, OssieToNeo4jConverter

# A small ontology with a subtype, which drops nothing on the way to Neo4j.
PEOPLE_OSSIE = """\
version: 0.3.0.dev0
name: People
concepts:
- name: Name
  type: ValueType
  extends: [String]
- name: Person
  type: EntityType
  identify_by: [name]
  relationships:
  - name: name
    roles: [{concept: Name}]
    verbalizes: ['{Person} is called {Name}']
    multiplicity: OneToOne
  - name: knows
    roles: [{concept: Person}]
    verbalizes: ['{Person} knows {Person}']
- name: Employee
  type: EntityType
  extends: [Person]
"""

# A small Neo4j model: keys, a required property, allowed values, a
# relationship with a property and one without.
MOVIES_NEO4J = """\
schema: https://neo4j.com/docs/ontology-graph-spec/3.0.0/schema.json
version: "1"
id: Movies
description: People and the movies they acted in.
nodes:
  person:
    label: Person
    description: A person.
    properties:
      name:
        type: STRING
        key: true
      born:
        type: INTEGER
  movie:
    label: Movie
    properties:
      title:
        type: STRING
        key: true
      released:
        type: DATE
        must_exist: true
      status:
        type: STRING
        one_of: [Released, Planned]
relationships:
  acted-in:
    type: ACTED_IN
    description: The person acted in the movie.
    from:
      node: person
    to:
      node: movie
    properties:
      roles:
        type: LIST<STRING>
  directed:
    type: DIRECTED
    from:
      node: person
    to:
      node: movie
"""


def _no_warnings(convert, *args, **kwargs):
    """Call *convert*, failing on any warning: only use it for input that
    crosses over in full, such as People and Movies."""
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        return convert(*args, **kwargs)


def _people_neo4j(**options) -> dict:
    return yaml.safe_load(_no_warnings(
        OssieToNeo4jConverter.convert_spec,
        OssieOntologyModel.from_ossie_yaml(PEOPLE_OSSIE),
        schema_id="https://example.org/people",
        **options,
    ))


def _flights_neo4j(model: OssieOntology, **options) -> str:
    # Flights has mappings and `derived_by` rules that Neo4j here cannot hold;
    # the warnings about them are checked in their own test.
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return OssieToNeo4jConverter.convert(
            model, schema_id="https://example.org/flights", **options
        )


def _node_by_label(model: dict, label: str) -> dict:
    """The node with *label* as its own label, whether written as `label` or
    as `labels.identifier`."""
    return next(
        node for node in model["nodes"].values()
        if node.get("label", node.get("labels", {}).get("identifier")) == label
    )


@pytest.fixture(scope="module")
def flights_neo4j(flights_model: OssieOntology) -> dict:
    return yaml.safe_load(_flights_neo4j(flights_model))


@pytest.fixture(scope="module")
def movies_spec() -> OssieOntologyModel:
    return _no_warnings(Neo4jToOssieConverter().convert_to_spec, MOVIES_NEO4J)


# Ossie -> Neo4j


def test_entity_types_become_nodes(flights_model: OssieOntology, flights_neo4j: dict):
    assert flights_neo4j["schema"] == "https://neo4j.com/docs/ontology-graph-spec/3.0.0/schema.json"
    assert flights_neo4j["id"] == "Flights"
    entity_types = {
        c.name for c in OssieToSpecConverter.convert(flights_model).concepts
        if c.type == "EntityType"
    }
    labels = {node["label"] for node in flights_neo4j["nodes"].values()}
    # A relationship with several roles becomes a node of its own, named
    # after its concept and itself.
    assert labels == entity_types | {
        "FlightRegistersLatitudeSeries",
        "FlightRegistersLongitudeSeries",
    }


def test_relationship_to_a_value_type_becomes_a_property(flights_neo4j: dict):
    latitude = _node_by_label(flights_neo4j, "Airport")["properties"]["latitude"]
    assert latitude["type"] == "FLOAT"
    # `requires: [Airport.latitude]`.
    assert latitude["must_exist"] is True
    # The value type has no Neo4j field: its name is kept as custom data.
    assert latitude["extensions"]["custom"]["linkml"]["range"] == "DegreesLatitude"
    assert latitude["reference"] == "https://example.org/flights/Airport.latitude"


def test_relationship_to_an_entity_type_becomes_a_relationship(flights_neo4j: dict):
    nodes = flights_neo4j["nodes"]
    (city,) = [r for r in flights_neo4j["relationships"].values() if r["type"] == "CITY"]
    assert nodes[city["from"]["node"]]["label"] == "Airport"
    assert nodes[city["to"]["node"]]["label"] == "City"
    # ManyToOne: at most one city per airport.
    assert city["from"]["max_count"] == 1


def test_identify_by_becomes_a_key(flights_neo4j: dict):
    assert _node_by_label(flights_neo4j, "Airport")["properties"]["code"]["key"] is True
    # A key of several parts is a UNIQUE constraint.
    constraints = _node_by_label(flights_neo4j, "City")["constraints"]
    assert list(constraints.values()) == [{"type": "UNIQUE", "properties": ["name", "state"]}]


def test_allowed_values_become_one_of(flights_neo4j: dict):
    code = _node_by_label(flights_neo4j, "CancelationReason")["properties"]["code"]
    assert (code["type"], code["one_of"]) == ("STRING", ["A", "B", "C", "D"])


def test_subtype_gets_the_labels_of_its_ancestors():
    neo4j = _people_neo4j()
    employee = _node_by_label(neo4j, "Employee")
    assert employee["labels"]["implied"] == ["Person"]
    # A node holds its inherited properties as well.
    assert employee["properties"]["name"]["key"] is True
    (knows,) = neo4j["relationships"].values()
    assert knows["type"] == "KNOWS"
    # No multiplicity: any number of people, so no counts at all.
    assert set(knows["from"]) == {"node"}


def test_what_neo4j_cannot_hold_is_warned_about(flights_model: OssieOntology):
    with pytest.warns(UserWarning) as record:
        OssieToNeo4jConverter.convert(flights_model)
    # Only keywords are matched, as ohi may reword its messages in any release.
    messages = [str(w.message).lower() for w in record]
    assert any("mapping" in m for m in messages)
    assert any("derived_by" in m for m in messages)
    # The warnings point at the caller, not at this package.
    assert all(w.filename == __file__ for w in record)


def test_generator_warnings_are_reported(monkeypatch: pytest.MonkeyPatch):
    # Nothing an Ossie document can say makes the LinkML -> Neo4j step warn
    # today, as its warnings are about LinkML features Ossie does not use. So
    # the generator is replaced, to check that its warnings get through.
    def neo4j_ontology_with_warnings(self, **options):
        return ohi_linkml.GeneratedDocument(
            document="id: People\n",
            warnings=[{"kind": "Something Neo4j cannot hold", "places": ["Person.a", "Person.b"]}],
        )

    monkeypatch.setattr(ohi_linkml.Schema, "neo4j_ontology_with_warnings", neo4j_ontology_with_warnings)
    with pytest.warns(UserWarning) as record:
        document = OssieToNeo4jConverter.convert_spec(OssieOntologyModel.from_ossie_yaml(PEOPLE_OSSIE))
    assert document == "id: People\n"
    assert [str(w.message) for w in record] == [
        "Something Neo4j cannot hold (2): Person.a; Person.b"
    ]
    assert all(w.filename == __file__ for w in record)


def test_json_output():
    text = _no_warnings(
        OssieToNeo4jConverter.convert_spec,
        OssieOntologyModel.from_ossie_yaml(PEOPLE_OSSIE),
        schema_id="https://example.org/people",
        output_format="json",
    )
    assert json.loads(text) == _people_neo4j()


def test_spec_version():
    neo4j = _people_neo4j(spec_version="v1_1_0")
    assert neo4j["schema"] == "https://neo4j.com/docs/ontology-graph-spec/1.1.0/schema.json"
    assert _node_by_label(neo4j, "Person")["properties"]["name"]["type"] == "STRING"


def test_convert_file(flights_path: Path, flights_model: OssieOntology):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        from_file = OssieToNeo4jConverter.convert_file(
            flights_path, schema_id="https://example.org/flights"
        )
    assert yaml.safe_load(from_file) == yaml.safe_load(_flights_neo4j(flights_model))


def test_convert_and_convert_spec_agree(flights_model: OssieOntology):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        from_spec = OssieToNeo4jConverter.convert_spec(
            OssieToSpecConverter.convert(flights_model),
            schema_id="https://example.org/flights",
        )
    assert yaml.safe_load(from_spec) == yaml.safe_load(_flights_neo4j(flights_model))


# Neo4j -> Ossie


def _concept(spec: OssieOntologyModel, name: str):
    return next(c for c in spec.concepts if c.name == name)


def _relationships(spec: OssieOntologyModel, concept: str) -> dict:
    return {r.name: r for r in _concept(spec, concept).relationships}


def _role_concepts(spec: OssieOntologyModel, concept: str) -> dict:
    return {
        name: [role.concept for role in rel.roles]
        for name, rel in _relationships(spec, concept).items()
    }


def test_nodes_become_entity_types(movies_spec: OssieOntologyModel):
    assert movies_spec.name == "Movies"
    assert movies_spec.description == "People and the movies they acted in."
    assert _concept(movies_spec, "Person").type == "EntityType"
    assert _concept(movies_spec, "Person").description == "A person."
    assert _concept(movies_spec, "Movie").iri == "https://example.org/movies/Movie"


def test_properties_become_relationships_to_value_types(movies_spec: OssieOntologyModel):
    assert _role_concepts(movies_spec, "Movie") == {
        "title": ["String"],
        "released": ["Date"],
        "status": ["MovieStatus"],
    }
    movie = _relationships(movies_spec, "Movie")
    assert {name: rel.multiplicity for name, rel in movie.items()} == {
        "title": "OneToOne",
        "released": "ManyToOne",
        "status": "ManyToOne",
    }
    assert _concept(movies_spec, "Movie").identify_by == ["title"]
    # `must_exist` makes a property required.
    assert _concept(movies_spec, "Movie").requires == ["Movie.released"]


def test_one_of_becomes_a_value_type_with_its_values(movies_spec: OssieOntologyModel):
    status = _concept(movies_spec, "MovieStatus")
    assert (status.type, status.extends) == ("ValueType", ["String"])
    assert status.requires == ["MovieStatus IN ('Released', 'Planned')"]


def test_relationship_without_properties(movies_spec: OssieOntologyModel):
    # A relationship of the node it starts from. No counts: any number.
    directed = _relationships(movies_spec, "Person")["directed"]
    assert [r.concept for r in directed.roles] == ["Movie"]
    assert directed.multiplicity is None


def test_relationship_with_properties_becomes_an_entity_type(movies_spec: OssieOntologyModel):
    # Ossie has no properties on relationships, so ACTED_IN, which has one,
    # becomes an entity type with a relationship to each end.
    acted_in = _concept(movies_spec, "ActedIn")
    assert acted_in.type == "EntityType"
    assert acted_in.description == "The person acted in the movie."
    assert _role_concepts(movies_spec, "ActedIn") == {
        "person": ["Person"],
        "movie": ["Movie"],
        "roles": ["String"],
    }
    assert acted_in.requires == ["ActedIn.person", "ActedIn.movie"]
    assert "acted_in" not in _relationships(movies_spec, "Person")


def test_counts():
    document = MOVIES_NEO4J.replace(
        "  directed:\n    type: DIRECTED\n    from:\n      node: person\n",
        "  directed:\n    type: DIRECTED\n    from:\n      node: person\n"
        "      min_count: 1\n      max_count: 1\n",
    )
    assert document != MOVIES_NEO4J
    spec = _no_warnings(Neo4jToOssieConverter().convert_to_spec, document)
    assert _relationships(spec, "Person")["directed"].multiplicity == "ManyToOne"
    assert _concept(spec, "Person").requires == ["Person.directed"]


def test_json_input(movies_spec: OssieOntologyModel):
    document = json.dumps(yaml.safe_load(MOVIES_NEO4J))
    from_json = _no_warnings(Neo4jToOssieConverter().convert_to_spec, document)
    assert from_json == movies_spec


def test_schema_id():
    spec = _no_warnings(
        Neo4jToOssieConverter().convert_to_spec, MOVIES_NEO4J, schema_id="https://example.com/films"
    )
    assert _concept(spec, "Movie").iri == "https://example.com/films/Movie"


def test_what_ossie_cannot_hold_is_warned_about():
    document = MOVIES_NEO4J.replace(
        "      born:\n        type: INTEGER\n",
        "      born:\n        type: INTEGER\n      location:\n        type: POINT\n",
    )
    assert document != MOVIES_NEO4J
    with pytest.warns(UserWarning) as record:
        spec = Neo4jToOssieConverter().convert_to_spec(document)
    assert any("POINT" in str(w.message) for w in record)
    assert all(w.filename == __file__ for w in record)
    # Read as the closest type there is.
    assert _role_concepts(spec, "Person")["location"] == ["String"]


def test_runtime_model_is_built(tmp_path: Path):
    path = tmp_path / "movies.yaml"
    path.write_text(MOVIES_NEO4J, encoding="utf-8")
    model = _no_warnings(Neo4jToOssieConverter().convert_file, path)
    assert isinstance(model, OssieOntology)
    assert model.ontology.lookup_concept("MovieStatus").is_value_type
    # Raw-formula conversion remains available as an alternative.
    _no_warnings(Neo4jToOssieConverter(formula_factory=FormulaFactory()).convert, MOVIES_NEO4J)


def test_spec_then_model(movies_spec: OssieOntologyModel):
    # The same model as `convert`, built in two steps.
    model = Neo4jToOssieConverter().to_model(movies_spec)
    assert {c.name for c in model.ontology.concepts() if not c.is_builtin} == {
        "Person", "Movie", "MovieStatus", "ActedIn",
    }


# Both ways


def test_round_trip_keeps_nodes_subtypes_and_keys():
    neo4j = _no_warnings(
        OssieToNeo4jConverter.convert_spec,
        OssieOntologyModel.from_ossie_yaml(PEOPLE_OSSIE),
        schema_id="https://example.org/people",
    )
    back = _no_warnings(Neo4jToOssieConverter().convert_to_spec, neo4j)
    assert back.name == "People"
    # The value type comes back by name, from the custom data.
    assert {c.name for c in back.concepts} == {"Person", "Employee", "Name"}
    assert _concept(back, "Employee").extends == ["Person"]
    assert _concept(back, "Name").extends == ["String"]
    assert _role_concepts(back, "Person") == {"name": ["Name"], "knows": ["Person"]}
    person = _relationships(back, "Person")
    # `name` was OneToOne and the key, and comes back as both.
    assert person["name"].multiplicity == "OneToOne"
    assert _concept(back, "Person").identify_by == ["name"]
    assert person["knows"].multiplicity is None


def test_round_trip_through_an_older_spec_version():
    # OGS 1.1.0 models are read as well.
    old = _no_warnings(
        OssieToNeo4jConverter.convert_spec,
        OssieOntologyModel.from_ossie_yaml(PEOPLE_OSSIE),
        spec_version="v1_1_0",
    )
    back = _no_warnings(Neo4jToOssieConverter().convert_to_spec, old)
    assert {c.name for c in back.concepts} == {"Person", "Employee", "Name"}


def test_round_trip_turns_a_relationship_with_properties_into_a_node(movies_spec: OssieOntologyModel):
    # Once ACTED_IN is an entity type in Ossie, nothing marks it as having been
    # a relationship, so it goes back to Neo4j as a node. DIRECTED stays a
    # relationship.
    neo4j = yaml.safe_load(_no_warnings(OssieToNeo4jConverter.convert_spec, movies_spec))
    assert {node["label"] for node in neo4j["nodes"].values()} == {"Person", "Movie", "ActedIn"}
    assert {r["type"] for r in neo4j["relationships"].values()} == {"DIRECTED", "PERSON", "MOVIE"}
