import React, { useState, useEffect } from 'react';
import {
  View,
  Text,
  StyleSheet,
  FlatList,
  TouchableOpacity,
  ActivityIndicator,
  Alert,
} from 'react-native';
import { Header } from '../components/Header';
import { MobileWorkflow, MobileWorkflowApproval } from '../types';
import { mobileApi } from '../services/api_client';
import { colors, radii, typography, spacing } from '../theme/tokens';

interface WorkflowsScreenProps {
  onOpenPairing: () => void;
}

export const WorkflowsScreen: React.FC<WorkflowsScreenProps> = ({ onOpenPairing }) => {
  const [workflows, setWorkflows] = useState<MobileWorkflow[]>([]);
  const [pendingApprovals, setPendingApprovals] = useState<MobileWorkflowApproval[]>([]);
  const [isLoading, setIsLoading] = useState<boolean>(true);
  const [isOnline, setIsOnline] = useState<boolean>(false);
  const [processingId, setProcessingId] = useState<string | null>(null);

  const loadWorkflows = async () => {
    try {
      setIsLoading(true);
      const probe = await mobileApi.probeConnection();
      setIsOnline(probe.connected);
      if (probe.connected) {
        const data = await mobileApi.getWorkflows();
        setWorkflows(data.workflows || []);
        setPendingApprovals(data.pending_approvals || []);
      }
    } catch (err: any) {
      if (err?.name === 'AuthenticationExpiredOrRevokedError') {
        onOpenPairing();
        return;
      }
      console.log('Workflows fetch error:', mobileApi.sanitizeErrorMessage(String(err)));
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    loadWorkflows();
    const timer = setInterval(loadWorkflows, 5000);
    return () => clearInterval(timer);
  }, []);

  const handleApprovalDecision = async (
    approval: MobileWorkflowApproval,
    approved: boolean
  ) => {
    setProcessingId(approval.id);
    try {
      const res = await mobileApi.decideWorkflowApproval(
        approval.id,
        approval.confirmation_token,
        approved,
        'Mobile companion decision'
      );
      if (res.success) {
        Alert.alert(
          approved ? 'Step Approved' : 'Step Rejected',
          approved
            ? 'Execution will now resume on Windows desktop.'
            : 'Execution was aborted safely.'
        );
        // Remove locally
        setPendingApprovals((prev) => prev.filter((a) => a.id !== approval.id));
        await loadWorkflows();
      } else {
        Alert.alert('Decision Failed', res.message);
      }
    } catch (err) {
      Alert.alert('Error', mobileApi.sanitizeErrorMessage(String(err)));
    } finally {
      setProcessingId(null);
    }
  };

  const renderApprovalCard = (approval: MobileWorkflowApproval) => {
    const isProcessing = processingId === approval.id;
    return (
      <View key={approval.id} style={styles.approvalCard}>
        <View style={styles.approvalHeader}>
          <Text style={styles.approvalBadge}>HUMAN OVERSIGHT REQUIRED</Text>
          <Text style={styles.riskBadge}>{approval.risk_level.toUpperCase()} RISK</Text>
        </View>

        <Text style={styles.actionType}>{approval.action_type}</Text>
        <Text style={styles.actionSummary}>{approval.action_summary}</Text>

        <View style={styles.paramsBox}>
          <Text style={styles.paramsText} numberOfLines={2}>
            Params: {JSON.stringify(approval.parameters)}
          </Text>
        </View>

        <View style={styles.approvalActions}>
          <TouchableOpacity
            style={[styles.decisionBtn, styles.rejectBtn]}
            onPress={() => handleApprovalDecision(approval, false)}
            disabled={isProcessing}
          >
            <Text style={styles.rejectText}>Reject</Text>
          </TouchableOpacity>
          <TouchableOpacity
            style={[styles.decisionBtn, styles.approveBtn]}
            onPress={() => handleApprovalDecision(approval, true)}
            disabled={isProcessing}
          >
            {isProcessing ? (
              <ActivityIndicator size="small" color="#000000" />
            ) : (
              <Text style={styles.approveText}>Approve & Execute</Text>
            )}
          </TouchableOpacity>
        </View>
      </View>
    );
  };

  const renderWorkflow = ({ item }: { item: MobileWorkflow }) => {
    const isRunning = item.status === 'Running';
    const isCompleted = item.status === 'Completed';

    return (
      <View style={styles.workflowCard}>
        <View style={styles.wfHeader}>
          <Text style={styles.wfTitle} numberOfLines={1}>
            {item.title}
          </Text>
          <View
            style={[
              styles.statusPill,
              {
                backgroundColor: isRunning
                  ? colors.cyanMuted
                  : isCompleted
                  ? colors.emeraldMuted
                  : colors.borderSubtle,
                borderColor: isRunning
                  ? colors.cyan
                  : isCompleted
                  ? colors.emerald
                  : colors.borderStrong,
              },
            ]}
          >
            <Text
              style={[
                styles.statusText,
                {
                  color: isRunning
                    ? colors.cyan
                    : isCompleted
                    ? colors.emerald
                    : colors.textSecondary,
                },
              ]}
            >
              {item.status.toUpperCase()}
            </Text>
          </View>
        </View>

        <Text style={styles.wfGoal} numberOfLines={2}>
          {item.goal}
        </Text>

        <View style={styles.progressRow}>
          <Text style={styles.stepCount}>
            Steps: {item.completed_steps} / {item.total_steps}
          </Text>
          <Text style={styles.wfDate}>
            {new Date(item.updated_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
          </Text>
        </View>
      </View>
    );
  };

  return (
    <View style={styles.container}>
      <Header title="Workflows & Approvals" isOnline={isOnline} onOpenPairing={onOpenPairing} />

      <FlatList
        data={workflows}
        keyExtractor={(item) => item.id}
        renderItem={renderWorkflow}
        contentContainerStyle={styles.list}
        refreshing={isLoading}
        onRefresh={loadWorkflows}
        ListHeaderComponent={
          pendingApprovals.length > 0 ? (
            <View style={styles.approvalsSection}>
              <Text style={styles.sectionTitle}>
                Pending Remote Approvals ({pendingApprovals.length})
              </Text>
              {pendingApprovals.map(renderApprovalCard)}
            </View>
          ) : null
        }
        ListEmptyComponent={
          !isLoading ? (
            <View style={styles.emptyContainer}>
              <Text style={styles.emptyTitle}>No Autonomous Workflows</Text>
              <Text style={styles.emptySubtitle}>
                Autonomous tasks started on your Windows desktop will appear here for real-time monitoring and oversight.
              </Text>
            </View>
          ) : null
        }
      />
    </View>
  );
};

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: colors.background,
  },
  list: {
    padding: spacing.md,
    gap: spacing.md,
    paddingBottom: 40,
  },
  approvalsSection: {
    marginBottom: spacing.md,
    gap: spacing.sm,
  },
  sectionTitle: {
    ...typography.caption,
    fontWeight: '700',
    color: colors.amber,
    letterSpacing: 0.5,
    textTransform: 'uppercase',
  },
  approvalCard: {
    backgroundColor: 'rgba(245, 158, 11, 0.08)',
    borderRadius: radii.lg,
    borderWidth: 1.5,
    borderColor: 'rgba(245, 158, 11, 0.4)',
    padding: spacing.md,
    gap: spacing.sm,
  },
  approvalHeader: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
  },
  approvalBadge: {
    ...typography.caption,
    color: colors.amber,
    fontWeight: '700',
    fontSize: 10,
  },
  riskBadge: {
    ...typography.mono,
    fontSize: 9,
    color: colors.rose,
    backgroundColor: colors.roseMuted,
    paddingHorizontal: 6,
    paddingVertical: 1,
    borderRadius: radii.sm,
  },
  actionType: {
    ...typography.bodyBold,
    fontFamily: 'monospace',
    color: colors.textPrimary,
  },
  actionSummary: {
    ...typography.body,
    fontSize: 13,
    color: colors.textSecondary,
  },
  paramsBox: {
    backgroundColor: colors.backgroundElevated,
    borderRadius: radii.sm,
    padding: spacing.sm,
  },
  paramsText: {
    ...typography.mono,
    fontSize: 10,
    color: colors.textMuted,
  },
  approvalActions: {
    flexDirection: 'row',
    gap: spacing.md,
    marginTop: 4,
  },
  decisionBtn: {
    flex: 1,
    height: 38,
    borderRadius: radii.md,
    alignItems: 'center',
    justifyContent: 'center',
  },
  rejectBtn: {
    backgroundColor: colors.backgroundCard,
    borderWidth: 1,
    borderColor: colors.borderSubtle,
  },
  rejectText: {
    color: colors.textSecondary,
    fontSize: 12,
    fontWeight: '600',
  },
  approveBtn: {
    backgroundColor: colors.cyan,
  },
  approveText: {
    color: '#000000',
    fontSize: 12,
    fontWeight: '700',
  },
  workflowCard: {
    backgroundColor: colors.backgroundCard,
    borderRadius: radii.lg,
    padding: spacing.md,
    borderWidth: 1,
    borderColor: colors.borderSubtle,
    gap: spacing.sm,
  },
  wfHeader: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    gap: spacing.sm,
  },
  wfTitle: {
    ...typography.bodyBold,
    flex: 1,
  },
  statusPill: {
    paddingHorizontal: 8,
    paddingVertical: 2,
    borderRadius: radii.sm,
    borderWidth: 1,
  },
  statusText: {
    fontSize: 9,
    fontWeight: '700',
    fontFamily: 'monospace',
  },
  wfGoal: {
    ...typography.caption,
    color: colors.textSecondary,
  },
  progressRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginTop: 4,
  },
  stepCount: {
    ...typography.mono,
    fontSize: 11,
    color: colors.cyan,
  },
  wfDate: {
    ...typography.caption,
    fontSize: 10,
  },
  emptyContainer: {
    padding: spacing.xxl,
    alignItems: 'center',
    gap: 8,
  },
  emptyTitle: {
    ...typography.h3,
  },
  emptySubtitle: {
    ...typography.caption,
    textAlign: 'center',
    maxWidth: 260,
  },
});
