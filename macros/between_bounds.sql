{% test between_bounds(model, column_name, min_value, max_value) %}
-- Generic test: fails for any row where column_name falls outside
-- [min_value, max_value]. Used to assert rates/ratios stay in [0, 1].
select {{ column_name }} as failing_value
from {{ model }}
where {{ column_name }} is not null
  and ({{ column_name }} < {{ min_value }} or {{ column_name }} > {{ max_value }})
{% endtest %}
