# Mixed-effects analysis of the P1 per-query result tables (card P1-retrieval, Addendum 1, items C and D).
# Reads the tables only and writes its outputs to the output directory. Called by p1_retrieval.analysis with:
#   Rscript analysis.R <table dir> <output dir> <seed> <schema version> <comma-separated columns>

MARGIN <- 0.03
RESAMPLES <- 10000
OPTIMIZER_SPREAD <- 0.01
MODEL_ID <- "bge-small-en-v1.5"
OPERATION_PARTITIONS <- c("operation", "operation+component")
# Each model's factors and their reference levels: the card's control cell, recursive-json + dense + F off
# + H none; model B has no recursive-json rows and takes the card's other comparator, operation + full + dense.
REFERENCES_A <- c(partition = "recursive-json", breadcrumb = "none", retriever = "dense", filter = "off")
REFERENCES_B <- c(partition = "operation", embedded_text = "full", breadcrumb = "none", retriever = "dense",
                  filter = "off")
# H = short enters only for the cells where none and long differ (the card's conditional), so it is never
# required for a comparison of the other levels.
CONDITIONAL <- c(breadcrumb = "short")
COVARIATES <- c("style", "author")
BOOL <- c(true = 1L, True = 1L, `TRUE` = 1L, `1` = 1L, false = 0L, False = 0L, `FALSE` = 0L, `0` = 0L)

# The version is checked before the columns, by the rule Contract applies to every artifact: at 0.x any
# other version is refused, from 1.0 on only another major version.
read_tables <- function(tables_dir, schema_version, columns) {
  paths <- sort(list.files(tables_dir, pattern = "^per_query.*\\.tsv$", full.names = TRUE))
  if (length(paths) == 0) stop("no per_query*.tsv table in ", tables_dir)
  contents <- lapply(paths, function(path) {
    content <- read.delim(path, stringsAsFactors = FALSE, na.strings = c("", "NA"), quote = "")
    found <- unique(as.character(content$schema_version))
    major <- sub("\\..*$", "", schema_version)
    refused <- found[found != schema_version & (major == "0" | sub("\\..*$", "", found) != major)]
    if (length(refused) > 0) {
      stop(basename(path), " at schema_version ", paste(refused, collapse = ", "), " refused: this code reads ",
           schema_version)
    }
    absent <- setdiff(columns, names(content))
    if (length(absent) > 0) stop(basename(path), " lacks columns: ", paste(absent, collapse = ", "))
    # hit_at_10 is a bool; R 4.1 reads true and True as text, TRUE as logical and 1 as integer.
    hit <- BOOL[as.character(content$hit_at_10)]
    if (anyNA(hit)) {
      stop(basename(path), " has hit_at_10 values that are not a bool: ",
           paste(unique(content$hit_at_10[is.na(hit)]), collapse = ", "))
    }
    content$hit_at_10 <- unname(hit)
    content
  })
  do.call(rbind, contents)
}

# The decision set (item D) under the card's model scope: own-scope rows of the one embedding model,
# on W-GURU documents with more than 10 operations.
select_decision_rows <- function(rows) {
  model <- sub("^BAAI/", "", rows$embedding_model)
  keep <- model == MODEL_ID & rows$condition == "own" & rows$workload == "w-guru" & rows$doc_ops > 10
  rows[keep, ]
}

prepare <- function(rows, references) {
  for (name in names(references)) {
    if (!references[[name]] %in% rows[[name]]) {
      stop(name, " has no ", references[[name]], " rows to compare against; found: ",
           paste(sort(unique(rows[[name]])), collapse = ", "))
    }
    rows[[name]] <- relevel(factor(rows[[name]]), references[[name]])
  }
  for (name in c(COVARIATES, "query_id", "document")) rows[[name]] <- factor(rows[[name]])
  rows$hit <- as.integer(rows$hit_at_10)
  rows
}

build_formula <- function(factors, with_document) {
  rhs <- paste0("(", paste(factors, collapse = " + "), ")^2 + ", paste(COVARIATES, collapse = " + "),
                " + (1 | query_id)", if (with_document) " + (1 | document)" else "")
  as.formula(paste("hit ~", rhs))
}

BOBYQA <- lme4::glmerControl(optimizer = "bobyqa", optCtrl = list(maxfun = 1e5))

# Step 2 refits with every optimizer of lme4::allFit's table that needs no extra package. allFit itself is not
# called: lme4 1.1.28's allFit stops before fitting unless dfoptim is installed (it filters its optimizer table
# with the default table's row index).
OPTIMIZERS <- list(
  bobyqa = BOBYQA,
  Nelder_Mead = lme4::glmerControl(optimizer = "Nelder_Mead", optCtrl = list(maxfun = 1e5)),
  nlminbwrap = lme4::glmerControl(optimizer = "nlminbwrap"),
  nloptwrap_neldermead = lme4::glmerControl(optimizer = "nloptwrap",
                                            optCtrl = list(algorithm = "NLOPT_LN_NELDERMEAD", maxeval = 1e5)),
  nloptwrap_bobyqa = lme4::glmerControl(optimizer = "nloptwrap",
                                        optCtrl = list(algorithm = "NLOPT_LN_BOBYQA", maxeval = 1e5)))

fit_once <- function(model_formula, rows, control) {
  problems <- character(0)
  fit <- withCallingHandlers(
    tryCatch(
      lme4::glmer(model_formula, rows, family = binomial, control = control),
      error = function(e) { problems <<- c(problems, paste("error:", conditionMessage(e))); NULL }),
    warning = function(w) {
      problems <<- c(problems, paste("warning:", conditionMessage(w)))
      invokeRestart("muffleWarning")
    },
    message = function(m) invokeRestart("muffleMessage"))
  if (!is.null(fit) && lme4::isSingular(fit)) problems <- c(problems, "singular fit")
  list(fit = fit, clean = !is.null(fit) && length(problems) == 0,
       outcome = if (length(problems) == 0) "clean" else gsub("\\s+", " ", paste(problems, collapse = "; ")))
}

#' Judge step 2 from the refits' fixed effects.
#'
#' @param estimates Named by optimizer: a list whose elements are each refit's fixed-effect estimates on the
#'   log-odds scale (a numeric vector), or a numeric vector holding one estimate per optimizer. NULL or NA
#'   marks a refit that errored.
#' @param outcomes Named character vector: why each errored refit failed, by optimizer, as fit_once records
#'   it; an errored optimizer it does not name is reported as "error".
#' @return list(accepted, spread, outcome). spread is the largest range of any one fixed effect across the
#'   refits that returned, on the log-odds scale, and NA when fewer than two returned. accepted is TRUE only
#'   when at least two returned and spread <= OPTIMIZER_SPREAD (0.01). outcome is the step-2 text the
#'   analysis writes to analysis_models.tsv.
judge_refits <- function(estimates, outcomes = character(0)) {
  estimates <- as.list(estimates)
  returned <- vapply(estimates, function(fixed) !is.null(fixed) && !all(is.na(fixed)), logical(1))
  fixed <- do.call(rbind, estimates[returned])
  spread <- if (sum(returned) > 1) max(apply(fixed, 2, function(coefficient) diff(range(coefficient)))) else NA
  accepted <- isTRUE(spread <= OPTIMIZER_SPREAD)
  failed <- names(estimates)[!returned]
  reasons <- ifelse(failed %in% names(outcomes), outcomes[failed], "error")
  failures <- if (length(failed) > 0) paste0(" (", paste(failed, reasons, collapse = "; "), ")") else ""
  agreement <- if (sum(returned) > 1) {
    sprintf("fixed-effect spread %s on the log-odds scale over the %d that returned", format(signif(spread, 3)),
            sum(returned))
  } else "fewer than two returned, so no spread"
  list(accepted = accepted, spread = spread,
       outcome = sprintf("%d of %d refits returned%s; %s; %s", sum(returned), length(estimates), failures, agreement,
                         if (accepted) "accepted" else "not accepted"))
}

# The refits run in parallel processes, one per optimizer, each to lme4's own end; each returns only its
# fixed effects and outcome, so the result does not depend on the scheduling.
refit_optimizers <- function(model_formula, rows) {
  attempts <- parallel::mclapply(OPTIMIZERS, function(control) {
    attempt <- fit_once(model_formula, rows, control)
    list(fixed = if (is.null(attempt$fit)) NULL else lme4::fixef(attempt$fit), outcome = attempt$outcome)
  }, mc.cores = length(OPTIMIZERS), mc.preschedule = FALSE)
  attempts <- lapply(attempts, function(attempt) {
    if (is.list(attempt)) attempt else list(fixed = NULL, outcome = "error: the refit process returned no result")
  })
  judge_refits(lapply(attempts, `[[`, "fixed"), vapply(attempts, `[[`, "", "outcome"))
}

# Steps 1 to 3, each step's outcome recorded; step 3 is steps 1 and 2 again without the document effect.
# Returns the accepted fit and its step, or a NULL fit at step 4. lme4 drops the columns the grid cannot
# estimate (the card never runs bm25-default with F on); `dropped` names them, from the first fit that returns.
fit_procedure <- function(references, rows) {
  outcome <- c(step_1 = "not run", step_2 = "not run", step_3 = "not run", step_4 = "not reached")
  dropped <- NULL
  finish <- function(fit, fit_step) list(fit = fit, step = fit_step, outcome = outcome, dropped = dropped)
  for (with_document in c(TRUE, FALSE)) {
    model_formula <- build_formula(names(references), with_document)
    attempt <- fit_once(model_formula, rows, BOBYQA)
    if (is.null(dropped) && !is.null(attempt$fit)) dropped <- names(attr(lme4::getME(attempt$fit, "X"), "col.dropped"))
    if (with_document) outcome["step_1"] <- attempt$outcome
    else outcome["step_3"] <- paste("first fit:", attempt$outcome)
    if (attempt$clean) return(finish(attempt$fit, if (with_document) "1" else "3"))
    if (is.null(attempt$fit)) next
    refits <- refit_optimizers(model_formula, rows)
    if (with_document) outcome["step_2"] <- refits$outcome
    else outcome["step_3"] <- paste0(outcome["step_3"], "; ", refits$outcome)
    if (refits$accepted) return(finish(attempt$fit, if (with_document) "2" else "3"))
  }
  outcome["step_4"] <- "reached"
  finish(NULL, "4")
}

tabulate_effects <- function(plan, model, estimate, lower, upper, rows, fit_step) {
  cbind(model = model, plan, effect = estimate, lower = lower, upper = upper, rows = rows,
        inert = !is.na(lower) & lower >= -MARGIN & upper <= MARGIN, fit_step = fit_step, stringsAsFactors = FALSE)
}

# Every pair of a factor's levels, a later level against an earlier one. The reference comes first, so the
# pairs against it are the level effects; all the pairs together decide whether the factor is inert.
list_contrasts <- function(cells, references) {
  do.call(rbind, lapply(names(references), function(term) {
    in_order <- c(references[[term]], setdiff(levels(cells[[term]]), references[[term]]))
    if (length(in_order) < 2) return(NULL)
    combos <- combn(in_order, 2)
    data.frame(factor = term, level = combos[2, ], reference = combos[1, ], within = NA_character_,
               at = NA_character_, stringsAsFactors = FALSE)
  }))
}

# Each two-way interaction as simple effects: every level of one factor against its reference within each
# level of another.
list_simple_effects <- function(cells, references) {
  against_reference <- list_contrasts(cells, references)
  against_reference <- against_reference[against_reference$reference == references[against_reference$factor],
                                         c("factor", "level", "reference")]
  splits <- do.call(rbind, lapply(names(references), function(by_term) {
    data.frame(within = by_term, at = levels(cells[[by_term]]), stringsAsFactors = FALSE)
  }))
  crossed <- merge(against_reference, splits, by = NULL)
  crossed <- crossed[crossed$factor != crossed$within, ]
  crossed[order(match(crossed$factor, names(references)), match(crossed$within, names(references))), ]
}

# Every pair is estimated twice: over the factor's common rows ("common", the card's comparison, which gives
# the level effects and decides inertness) and wherever that pair is estimable ("pair"). Simple effects take
# the second.
plan_contrasts <- function(cells, references, is_simple) {
  pairwise <- list_contrasts(cells, references)
  rbind(cbind(pairwise, support = "common"), cbind(pairwise, support = "pair"),
        if (is_simple) cbind(list_simple_effects(cells, references), support = "pair"))
}

EFFECTS <- paste("average marginal effects on the recall scale; steps 1 to 3: contrasts of the emmeans reference grid",
                 "regridded to probabilities, weighted by the observed rows of each combination of the other terms",
                 "(emmeans proportional weights, which for these all-categorical models equal the counterfactual",
                 "averaging emmeans offers from 1.8.2); step 4: paired bootstrap of per-query hit differences")

# Weights on the cells of a reference grid for the average marginal effect of one level against another:
# the mean over the observed rows of the difference between the two levels' predictions, each row keeping
# its other terms. That weighs each combination of the other terms by its observed rows, emmeans' weights =
# "proportional"; emmeans' counterfactuals argument, which averages over the rows directly, arrived in
# 1.8.2. Under "pair" support the combinations where both levels are estimable enter. Under "common"
# support only those where every pre-registered level of the factor is, so all of a factor's common
# contrasts share one set of rows: the card runs bm25-default only with F off, so retrievers are compared at
# F off and the filter over the other three retrievers; the conditional level is still compared wherever it
# and the other level are. `rows` is 0 when no combination qualifies.
weigh_contrast <- function(cells, term, level, versus, support) {
  conditional <- CONDITIONAL[names(CONDITIONAL) == term]
  needed <- if (support == "pair" || any(c(level, versus) %in% conditional)) c(level, versus)
            else setdiff(levels(cells[[term]]), conditional)
  others <- setdiff(names(cells), c(term, ".wgt.", "estimable"))
  combination <- do.call(paste, c(cells[others], sep = "\t"))
  estimable <- tapply(cells$estimable, list(combination, cells[[term]]), all)
  estimable[is.na(estimable)] <- FALSE
  kept <- rownames(estimable)[rowSums(!estimable[, needed, drop = FALSE]) == 0]
  rows <- tapply(cells$.wgt., combination, sum)[kept]
  signs <- (cells[[term]] == level) - (cells[[term]] == versus)
  structure(ifelse(combination %in% kept, signs * rows[combination] / sum(rows), 0), rows = sum(rows))
}

# Non-estimable cells come out of regrid as NA and take no weight; a simple effect takes only the cells at its
# `at`.
estimate_effects <- function(fit, rows, model, references, fit_step) {
  reference_grid <- suppressMessages(emmeans::regrid(emmeans::ref_grid(fit, data = rows)))
  cells <- cbind(reference_grid@grid, estimable = !is.na(predict(reference_grid)))
  plan <- plan_contrasts(cells, references, is_simple = TRUE)
  weightings <- lapply(seq_len(nrow(plan)), function(i) {
    inside <- cells
    if (!is.na(plan$within[i])) inside$estimable <- inside$estimable & inside[[plan$within[i]]] == plan$at[i]
    weigh_contrast(inside, plan$factor[i], plan$level[i], plan$reference[i], plan$support[i])
  })
  method <- setNames(lapply(weightings, as.numeric), paste0("contrast", seq_along(weightings)))
  interval <- as.data.frame(confint(emmeans::contrast(reference_grid, method = method, adjust = "none"),
                                    level = 0.95))
  counts <- vapply(weightings, attr, numeric(1), "rows")
  interval[counts == 0, c("estimate", "asymp.LCL", "asymp.UCL")] <- NA
  tabulate_effects(plan, model, interval$estimate, interval$asymp.LCL, interval$asymp.UCL, counts, fit_step)
}

# Paired over queries: each query's mean hit in each cell, weighed as the fitted contrasts weigh the cells
# (an observed cell counts as estimable). One resample matrix serves every contrast.
bootstrap_effects <- function(rows, model, references, seed) {
  factors <- names(references)
  cells <- cbind(aggregate(list(.wgt. = rows$hit), rows[factors], length), estimable = TRUE)
  cell_of_row <- match(do.call(paste, c(rows[factors], sep = "\t")), do.call(paste, c(cells[factors], sep = "\t")))
  hits <- tapply(rows$hit, list(rows$query_id, cell_of_row), mean)
  plan <- plan_contrasts(cells, references, is_simple = FALSE)
  queries <- nlevels(rows$query_id)
  set.seed(seed)
  draws <- matrix(sample.int(queries, queries * RESAMPLES, replace = TRUE), RESAMPLES)
  estimates <- vapply(seq_len(nrow(plan)), function(i) {
    weighting <- weigh_contrast(cells, plan$factor[i], plan$level[i], plan$reference[i], plan$support[i])
    if (attr(weighting, "rows") == 0) return(c(NA, NA, NA, 0))
    used <- weighting != 0
    per_query <- drop(hits[, used, drop = FALSE] %*% weighting[used])
    bounds <- quantile(rowMeans(matrix(per_query[draws], RESAMPLES)), c(0.025, 0.975), names = FALSE)
    c(mean(per_query), bounds, attr(weighting, "rows"))
  }, numeric(4))
  tabulate_effects(plan, model, estimates[1, ], estimates[2, ], estimates[3, ], estimates[4, ], "4")
}

analyse_model <- function(rows, model, references, seed) {
  result <- fit_procedure(references, rows)
  results <- if (is.null(result$fit)) bootstrap_effects(rows, model, references, seed)
             else estimate_effects(result$fit, rows, model, references, result$step)
  pairwise <- results[is.na(results$within), setdiff(names(results), c("within", "at"))]
  common <- pairwise[pairwise$support == "common", names(pairwise) != "support"]
  common$factor_inert <- ave(common$inert, common$factor, FUN = all)
  names(pairwise)[names(pairwise) == "reference"] <- "versus"
  list(effects = common[common$reference == references[common$factor], ], pairs = pairwise,
       simple = results[!is.na(results$within), !names(results) %in% c("inert", "support")],
       run = data.frame(model = model, fit_step = result$step, as.list(result$outcome), rows = nrow(rows),
                        dropped_columns = paste(result$dropped, collapse = " "),
                        queries = nlevels(rows$query_id),
                        interaction = if (result$step == "4") "not claimed" else "fitted",
                        stringsAsFactors = FALSE))
}

write_outputs <- function(out_dir, outputs, seed, schema_version) {
  for (name in names(outputs)) {
    output <- outputs[[name]]
    numbers <- intersect(c("effect", "lower", "upper"), names(output))
    output[numbers] <- lapply(output[numbers], signif, 8)
    write.table(output, file.path(out_dir, paste0("analysis_", name, ".tsv")), sep = "\t", quote = FALSE,
                row.names = FALSE)
  }
  meta <- data.frame(key = c("r", "lme4", "emmeans", "seed", "margin", "resamples", "schema_version", "effects",
                             "step_2_refits"),
                     value = c(R.version.string, as.character(packageVersion("lme4")),
                               as.character(packageVersion("emmeans")), seed, MARGIN, RESAMPLES, schema_version,
                               EFFECTS, paste(names(OPTIMIZERS), collapse = ", ")))
  write.table(meta, file.path(out_dir, "analysis_run.tsv"), sep = "\t", quote = FALSE, row.names = FALSE)
}

main <- function(arguments) {
  tables_dir <- arguments[1]; out_dir <- arguments[2]; seed <- as.integer(arguments[3])
  schema_version <- arguments[4]; columns <- strsplit(arguments[5], ",")[[1]]
  rows <- select_decision_rows(read_tables(tables_dir, schema_version, columns))
  rows_a <- prepare(rows, REFERENCES_A)
  rows_b <- prepare(rows[rows$partition %in% OPERATION_PARTITIONS, ], REFERENCES_B)
  a <- analyse_model(rows_a, "A", REFERENCES_A, seed)
  b <- analyse_model(rows_b, "B", REFERENCES_B, seed)
  level_effects <- rbind(a$effects, b$effects)
  outputs <- list(effects = level_effects, pairs = rbind(a$pairs, b$pairs),
                  simple_effects = rbind(a$simple, b$simple), models = rbind(a$run, b$run))
  write_outputs(out_dir, outputs, seed, schema_version)
  claims <- paste(level_effects$model, level_effects$factor)
  for (claim in unique(claims)) {
    claimed <- level_effects[claims == claim, ]
    cat(sprintf("model %s  %s  %s  step %s\n", claimed$model[1], claimed$factor[1],
                if (claimed$factor_inert[1]) "inert" else "not inert", claimed$fit_step[1]))
    cat(sprintf("model %s  %s=%s vs %s  effect %+.4f  [%+.4f, %+.4f]  over %d rows  %s  step %s\n", claimed$model,
                claimed$factor, claimed$level, claimed$reference, claimed$effect, claimed$lower, claimed$upper,
                claimed$rows, ifelse(claimed$inert, "inert", "not inert"), claimed$fit_step), sep = "")
  }
  cat(sprintf("%s; lme4 %s; emmeans %s; seed %d\n", R.version.string, packageVersion("lme4"),
              packageVersion("emmeans"), seed))
}

if (sys.nframe() == 0) main(commandArgs(trailingOnly = TRUE))
