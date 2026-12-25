{#
  Robust z-score against the previous `window_rows` rows of the same athlete.
  The current row is never part of its own baseline. Mirrors
  src/metrics.py::rolling_robust_z: median and MAD first, standard deviation when
  the MAD is zero, and a fixed +/-10 when the baseline is perfectly flat.
#}
{% macro robust_z(column, window_rows, min_rows, partition='athlete_id', order='date') -%}
    {%- set frame -%}
        (partition by {{ partition }} order by {{ order }} rows between {{ window_rows }} preceding and 1 preceding)
    {%- endset -%}
    case
        when {{ column }} is null or count({{ column }}) over {{ frame }} < {{ min_rows }} then null
        when 1.4826 * mad({{ column }}) over {{ frame }} >= 1e-8
            then ({{ column }} - median({{ column }}) over {{ frame }}) / (1.4826 * mad({{ column }}) over {{ frame }})
        when stddev_samp({{ column }}) over {{ frame }} >= 1e-8
            then ({{ column }} - median({{ column }}) over {{ frame }}) / stddev_samp({{ column }}) over {{ frame }}
        when abs({{ column }} - median({{ column }}) over {{ frame }}) <= 1e-12 then 0.0
        else 10.0 * sign({{ column }} - median({{ column }}) over {{ frame }})
    end
{%- endmacro %}
