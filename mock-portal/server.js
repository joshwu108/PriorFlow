const express = require("express");

const app = express();
const submissions = [];

app.use(express.urlencoded({ extended: false }));
app.use(express.json());

function renderForm() {
  return `<!doctype html>
<html lang="en">
  <head>
    <meta charset="utf-8" />
    <title>PriorFlow Mock CoverMyMeds Portal</title>
    <style>
      body { font-family: sans-serif; max-width: 780px; margin: 2rem auto; padding: 0 1rem; }
      form { display: grid; gap: 0.75rem; }
      label { display: grid; gap: 0.25rem; font-size: 0.95rem; }
      input, textarea { padding: 0.65rem; border: 1px solid #ccc; border-radius: 6px; }
      button { width: fit-content; padding: 0.75rem 1rem; border: 0; border-radius: 6px; background: #111; color: white; cursor: pointer; }
    </style>
  </head>
  <body>
    <h1>Mock CoverMyMeds Portal</h1>
    <p>Regression target for PriorFlow integration tests.</p>
    <form action="/submit" method="post">
      <label>Patient Name <input name="patientName" /></label>
      <label>Date of Birth <input name="dateOfBirth" /></label>
      <label>Diagnosis Code <input name="diagnosisCode" /></label>
      <label>Procedure Code <input name="procedureCode" /></label>
      <label>Clinical Justification <textarea name="clinicalJustification" rows="4"></textarea></label>
      <button type="submit">Submit Prior Authorization</button>
    </form>
  </body>
</html>`;
}

app.get("/", (_req, res) => {
  res.type("html").send(renderForm());
});

app.post("/submit", (req, res) => {
  const confirmationId = `CMM-MOCK-${Date.now()}`;
  const payload = {
    confirmationId,
    submittedAt: new Date().toISOString(),
    patientName: req.body.patientName || "",
    dateOfBirth: req.body.dateOfBirth || "",
    diagnosisCode: req.body.diagnosisCode || "",
    procedureCode: req.body.procedureCode || "",
    clinicalJustification: req.body.clinicalJustification || "",
    status: "submitted",
  };
  submissions.push(payload);
  res.json(payload);
});

app.get("/submissions", (_req, res) => {
  res.json({ count: submissions.length, submissions });
});

if (require.main === module) {
  const port = Number(process.env.PORT || 3011);
  app.listen(port, () => {
    console.log(`Mock portal listening on http://localhost:${port}`);
  });
}

module.exports = app;
