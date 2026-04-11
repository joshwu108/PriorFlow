const test = require("node:test");
const assert = require("node:assert/strict");

const app = require("../server");

test("submit endpoint returns a confirmation id", async () => {
  const server = app.listen(0);
  await new Promise((resolve) => server.once("listening", resolve));

  try {
    const { port } = server.address();
    const response = await fetch(`http://127.0.0.1:${port}/submit`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        patientName: "Jane Doe",
        dateOfBirth: "1989-02-03",
        diagnosisCode: "M06.9",
        procedureCode: "J0135",
        clinicalJustification: "Failed methotrexate and remains symptomatic.",
      }),
    });

    assert.equal(response.status, 200);
    const payload = await response.json();
    assert.match(payload.confirmationId, /^CMM-MOCK-/);
    assert.equal(payload.status, "submitted");
    assert.equal(payload.patientName, "Jane Doe");
  } finally {
    await new Promise((resolve, reject) => {
      server.close((error) => (error ? reject(error) : resolve()));
    });
  }
});
