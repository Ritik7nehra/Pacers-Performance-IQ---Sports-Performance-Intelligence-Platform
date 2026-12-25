#!/usr/bin/env Rscript

# Measurement-quality analysis for repeated athlete-testing trials.
# Uses base R so the script can run without additional packages.

args <- commandArgs(trailingOnly = TRUE)
input_path <- if (length(args) >= 1) args[[1]] else "data/clean/testing_long.csv"
output_dir <- if (length(args) >= 2) args[[2]] else "outputs/r_reliability"
metric_name <- if (length(args) >= 3) args[[3]] else "jump_height_cm"
test_name <- if (length(args) >= 4) args[[4]] else "CMJ"

dir.create(output_dir, recursive = TRUE, showWarnings = FALSE)

raw <- read.csv(input_path, stringsAsFactors = FALSE)
required <- c("test_session_id", "athlete_id", "date", "test_name", "metric_name", "trial_number", "value")
missing_columns <- setdiff(required, names(raw))
if (length(missing_columns) > 0) {
  stop(paste("Missing required columns:", paste(missing_columns, collapse = ", ")))
}

selected <- raw[raw$test_name == test_name & raw$metric_name == metric_name, ]
if (nrow(selected) == 0) {
  stop(sprintf("No rows found for %s / %s", test_name, metric_name))
}

selected$session_key <- paste(selected$test_session_id, selected$metric_name, sep = "|")
wide <- reshape(
  selected[, c("session_key", "trial_number", "value")],
  idvar = "session_key",
  timevar = "trial_number",
  direction = "wide"
)
trial_columns <- grep("^value\\.", names(wide), value = TRUE)
complete <- wide[complete.cases(wide[, trial_columns, drop = FALSE]), ]
trial_matrix <- as.matrix(complete[, trial_columns, drop = FALSE])

icc_2_1 <- function(x) {
  x <- as.matrix(x)
  n <- nrow(x)
  k <- ncol(x)
  if (n < 2 || k < 2) return(NA_real_)

  grand_mean <- mean(x)
  row_means <- rowMeans(x)
  column_means <- colMeans(x)

  ms_rows <- k * sum((row_means - grand_mean)^2) / (n - 1)
  ms_columns <- n * sum((column_means - grand_mean)^2) / (k - 1)

  residual <- x - row_means - rep(column_means, each = n) + grand_mean
  ms_error <- sum(residual^2) / ((n - 1) * (k - 1))

  numerator <- ms_rows - ms_error
  denominator <- ms_rows + (k - 1) * ms_error + (k * (ms_columns - ms_error) / n)
  if (abs(denominator) < .Machine$double.eps) return(NA_real_)
  numerator / denominator
}

session_stats <- do.call(
  rbind,
  lapply(split(selected, selected$session_key), function(x) {
    values <- x$value[is.finite(x$value)]
    data.frame(
      session_key = x$session_key[[1]],
      athlete_id = x$athlete_id[[1]],
      date = x$date[[1]],
      n_trials = length(values),
      session_mean = mean(values),
      session_sd = if (length(values) > 1) sd(values) else NA_real_,
      session_cv_pct = if (length(values) > 1 && abs(mean(values)) > .Machine$double.eps) {
        sd(values) / abs(mean(values)) * 100
      } else {
        NA_real_
      }
    )
  })
)

pooled_within_variance <- with(
  session_stats,
  sum((n_trials - 1) * session_sd^2, na.rm = TRUE) / sum(n_trials - 1, na.rm = TRUE)
)
typical_error <- sqrt(pooled_within_variance)
between_session_sd <- sd(session_stats$session_mean, na.rm = TRUE)
icc_value <- icc_2_1(trial_matrix)
sem <- if (is.finite(icc_value)) between_session_sd * sqrt(max(0, 1 - icc_value)) else NA_real_
smallest_worthwhile_change <- 0.2 * between_session_sd

summary_table <- data.frame(
  test_name = test_name,
  metric_name = metric_name,
  sessions = nrow(session_stats),
  complete_sessions_for_icc = nrow(trial_matrix),
  trials_per_complete_session = ncol(trial_matrix),
  icc_2_1_absolute_agreement = icc_value,
  median_session_cv_pct = median(session_stats$session_cv_pct, na.rm = TRUE),
  p90_session_cv_pct = as.numeric(quantile(session_stats$session_cv_pct, 0.90, na.rm = TRUE)),
  typical_error = typical_error,
  between_session_sd = between_session_sd,
  standard_error_of_measurement = sem,
  smallest_worthwhile_change_demo = smallest_worthwhile_change
)

athlete_summary <- aggregate(
  cbind(session_mean, session_cv_pct) ~ athlete_id,
  data = session_stats,
  FUN = function(x) c(mean = mean(x, na.rm = TRUE), median = median(x, na.rm = TRUE), n = sum(is.finite(x)))
)
# Flatten matrix-valued aggregate columns into readable fields.
athlete_output <- data.frame(
  athlete_id = athlete_summary$athlete_id,
  mean_session_value = athlete_summary$session_mean[, "mean"],
  median_session_value = athlete_summary$session_mean[, "median"],
  observed_sessions = athlete_summary$session_mean[, "n"],
  mean_session_cv_pct = athlete_summary$session_cv_pct[, "mean"],
  median_session_cv_pct = athlete_summary$session_cv_pct[, "median"]
)

write.csv(summary_table, file.path(output_dir, "reliability_summary.csv"), row.names = FALSE)
write.csv(session_stats, file.path(output_dir, "session_reliability.csv"), row.names = FALSE)
write.csv(athlete_output, file.path(output_dir, "athlete_reliability.csv"), row.names = FALSE)

png(file.path(output_dir, "session_cv_distribution.png"), width = 1200, height = 700, res = 130)
hist(
  session_stats$session_cv_pct,
  breaks = 30,
  main = sprintf("Within-session CV: %s / %s", test_name, metric_name),
  xlab = "Coefficient of variation (%)",
  col = "grey80",
  border = "white"
)
abline(v = median(session_stats$session_cv_pct, na.rm = TRUE), lwd = 2, lty = 2)
dev.off()

print(summary_table)
cat(sprintf("Outputs written to %s\n", output_dir))
