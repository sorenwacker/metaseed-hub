/**
 * Ontology lookup on the draft editor's term inputs.
 *
 * The editor and its wiring are metaseed's (spec_builder/frame.html, metaseed
 * ADR 012); the lookup is the hub's, because it asks the hub's suggestions
 * endpoint, which this script's tag names as data-suggest-url. Loaded after
 * metaseed's ontology-autocomplete.js.
 */

(function() {
    'use strict';

    var suggestEndpoint = document.currentScript.dataset.suggestUrl;

    OntologyAutocomplete.create({
        suggestUrl: function(query, input) {
            // Support both data-ontologies (comma-separated list) and
            // data-ontology-filter (single ontology).
            var ontologies = input.dataset.ontologies || input.dataset.ontologyFilter || '';
            var url = suggestEndpoint + '?q=' + encodeURIComponent(query);
            if (ontologies) {
                url += '&ontology=' + encodeURIComponent(ontologies);
            }
            return url;
        }
    });
})();
