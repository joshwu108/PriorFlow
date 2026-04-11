import { query, mutation } from "./_generated/server";
import { v } from "convex/values";

export const list = query({
  handler: async (ctx) => ctx.db.query("paRequests").collect(),
});

export const getByMrn = query({
  args: { mrn: v.string() },
  handler: async (ctx, args) =>
    ctx.db.query("paRequests").withIndex("by_mrn", (q) => q.eq("mrn", args.mrn)).collect(),
});

export const getByStatus = query({
  args: { status: v.string() },
  handler: async (ctx, args) =>
    ctx.db.query("paRequests").withIndex("by_status", (q) => q.eq("status", args.status)).collect(),
});

export const create = mutation({
  args: {
    mrn: v.string(),
    portal: v.string(),
    medicationOrProcedure: v.string(),
    status: v.string(),
    fieldsFilled: v.array(v.string()),
    gapsDetected: v.array(v.string()),
    justificationSummary: v.optional(v.string()),
    submissionId: v.optional(v.string()),
    gifPath: v.optional(v.string()),
    policyRulesRef: v.optional(v.string()),
    confidenceScore: v.optional(v.number()),
    requiresHumanReview: v.optional(v.boolean()),
    reviewFields: v.optional(
      v.array(
        v.object({
          fieldName: v.string(),
          sourceKey: v.string(),
          value: v.string(),
          llmCertainty: v.number(),
          semanticSimilarity: v.number(),
          historicalAccuracy: v.number(),
          confidence: v.number(),
          hitlRequired: v.boolean(),
        })
      )
    ),
    denialReason: v.optional(v.string()),
    notes: v.optional(v.string()),
    createdAt: v.number(),
    updatedAt: v.number(),
  },
  handler: async (ctx, args) => ctx.db.insert("paRequests", args),
});

export const upsertByMrnPortal = mutation({
  args: {
    mrn: v.string(),
    portal: v.string(),
    medicationOrProcedure: v.string(),
    status: v.string(),
    fieldsFilled: v.array(v.string()),
    gapsDetected: v.array(v.string()),
    justificationSummary: v.optional(v.string()),
    submissionId: v.optional(v.string()),
    gifPath: v.optional(v.string()),
    policyRulesRef: v.optional(v.string()),
    confidenceScore: v.optional(v.number()),
    requiresHumanReview: v.optional(v.boolean()),
    reviewFields: v.optional(
      v.array(
        v.object({
          fieldName: v.string(),
          sourceKey: v.string(),
          value: v.string(),
          llmCertainty: v.number(),
          semanticSimilarity: v.number(),
          historicalAccuracy: v.number(),
          confidence: v.number(),
          hitlRequired: v.boolean(),
        })
      )
    ),
    denialReason: v.optional(v.string()),
    notes: v.optional(v.string()),
    createdAt: v.number(),
    updatedAt: v.number(),
  },
  handler: async (ctx, args) => {
    const existing = await ctx.db
      .query("paRequests")
      .withIndex("by_mrn_portal", (q) =>
        q.eq("mrn", args.mrn).eq("portal", args.portal)
      )
      .first();

    if (existing) {
      await ctx.db.patch(existing._id, args);
      return existing._id;
    }

    return await ctx.db.insert("paRequests", args);
  },
});

export const updateStatus = mutation({
  args: {
    id: v.id("paRequests"),
    status: v.string(),
    denialReason: v.optional(v.string()),
    notes: v.optional(v.string()),
    updatedAt: v.number(),
  },
  handler: async (ctx, args) => {
    const existing = await ctx.db.get(args.id);
    if (!existing) throw new Error("PA request not found");
    const patch: Record<string, unknown> = {
      status: args.status,
      updatedAt: args.updatedAt,
    };
    if (args.denialReason !== undefined) patch.denialReason = args.denialReason;
    if (args.notes !== undefined) patch.notes = args.notes;
    await ctx.db.patch(args.id, patch);
    return { ...existing, ...patch };
  },
});

export const updateStatusByMrnPortal = mutation({
  args: {
    mrn: v.string(),
    portal: v.string(),
    status: v.string(),
    denialReason: v.optional(v.string()),
    notes: v.optional(v.string()),
    updatedAt: v.number(),
  },
  handler: async (ctx, args) => {
    const existing = await ctx.db
      .query("paRequests")
      .withIndex("by_mrn_portal", (q) =>
        q.eq("mrn", args.mrn).eq("portal", args.portal)
      )
      .first();

    if (!existing) {
      throw new Error("PA request not found");
    }

    const patch: Record<string, unknown> = {
      status: args.status,
      updatedAt: args.updatedAt,
    };
    if (args.denialReason !== undefined) patch.denialReason = args.denialReason;
    if (args.notes !== undefined) patch.notes = args.notes;

    await ctx.db.patch(existing._id, patch);
    return { ...existing, ...patch };
  },
});
