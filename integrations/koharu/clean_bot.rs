//! Headless adapter built inside the pinned upstream Koharu workspace.
use std::{collections::BTreeSet, path::PathBuf, sync::Arc, time::Duration};
use anyhow::{Result, bail, ensure};
use koharu_pipeline::{Event, Outcome, Pipeline, PipelineConfig, Request, Stage, Target};
use koharu_renderer::Renderer;
use koharu_scene::{Edit, Hash, Op, Session};
use parking_lot::Mutex;
use serde::Deserialize;

#[derive(Deserialize)]
struct Job {
    pages: Vec<PathBuf>,
    project: PathBuf,
    output: PathBuf,
    stages: BTreeSet<Stage>,
    config: Option<PipelineConfig>,
}

#[tokio::main]
async fn main() -> Result<()> {
    let manifest = std::env::args_os().nth(1).expect("usage: clean_bot MANIFEST.json");
    let job: Job = serde_json::from_slice(&std::fs::read(manifest)?)?;
    ensure!(!job.pages.is_empty() && !job.stages.is_empty(), "empty job");
    let mut session = Session::create(&job.project, koharu_scene::Meta::default())?;
    let mut ops = Vec::new();
    for (index, path) in job.pages.iter().enumerate() {
        let bytes = std::fs::read(path)?;
        let background = Some(Hash::of(&bytes));
        ops.push(Op::AddFile { bytes });
        ops.push(Op::AddPage { id: None, index, size: None, background });
    }
    session.apply(Edit { label: "Import".into(), ops })?;
    let session = Arc::new(Mutex::new(session));
    let config = match job.config {
        Some(config) => config,
        None => koharu_config::get::<PipelineConfig>()?,
    };
    let pipeline = Pipeline::new(config);
    let run = pipeline.run(Arc::clone(&session), Request {
        target: Target::Project, stages: job.stages, config: None,
    })?;
    loop {
        let history = pipeline.history(run, Duration::from_secs(30)).await?;
        // Even a Done outcome can include page-local failures. Never deliver partial success.
        if let Some(reason) = history.iter().find_map(|event| match event {
            Event::Failed { reason, .. } => Some(reason), _ => None,
        }) { bail!("page processing failed: {reason}"); }
        match history.last() {
            Some(Event::Ended { outcome: Outcome::Done, .. }) => break,
            Some(Event::Ended { outcome, .. }) => bail!("pipeline ended: {outcome:?}"),
            _ => (),
        }
    }
    std::fs::create_dir_all(&job.output)?;
    let renderer = Renderer::get();
    let session = session.lock();
    for (index, page) in session.project().pages().enumerate() {
        renderer.render(&session, page.id)?.rasterize()?.image
            .save(job.output.join(format!("{:03}.png", index + 1)))?;
    }
    Ok(())
}
